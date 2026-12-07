"""Dual-track fault-isolated announcement radar engine with 4-hop penetration."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TextIO

from .extractors import ImageOcrExtractor, WeChatArticleExtractor
from .models import CycleReport, NoticeItem, RadarConfig, SourceConfig, SourceRunReport
from .notifiers import NotifierPlugin, create_notifier_plugin, sanitize_webhook_error
from .rules import RuleEngine
from .sources import HttpFetcher, SourcePlugin, create_source_plugin, parse_detail_html
from .state import SQLiteStateStore


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class RadarEngine:
    """Orchestrates isolated source polling, 4-hop extraction, rule matching, and alerting."""

    def __init__(
        self,
        config: RadarConfig,
        state_store: SQLiteStateStore | None = None,
        fetcher: HttpFetcher | None = None,
        ocr_extractor: ImageOcrExtractor | None = None,
        notifiers: list[NotifierPlugin] | None = None,
        source_plugins: dict[str, SourcePlugin] | None = None,
        console_stream: TextIO | None = None,
    ) -> None:
        self.config = config
        self.state = state_store or SQLiteStateStore(config.state_db)
        self.fetcher = fetcher or HttpFetcher()
        self.wechat_extractor = WeChatArticleExtractor()
        self.ocr_extractor = ocr_extractor or ImageOcrExtractor(
            engine_name=config.ocr_engine,
            lang=config.ocr_lang,
        )
        self.rule_engine = RuleEngine()
        self._source_overrides = source_plugins or {}
        if notifiers is not None:
            self.notifiers = notifiers
        else:
            self.notifiers = [
                create_notifier_plugin(nf, console_stream=console_stream)
                for nf in config.notifiers
                if nf.enabled
            ]

    def _enrich_item(self, item: NoticeItem, src_cfg: SourceConfig) -> tuple[int, int]:
        """Execute hops 2..4: detail page -> public WeChat article -> 3x upscaled image OCR."""
        wechat_followed = 0
        ocr_processed = 0
        detail_parts: list[str] = []
        discovered_wechat = list(item.wechat_urls)
        discovered_images = list(item.image_urls)

        # Hop 2: Detail page penetration
        if src_cfg.fetch_detail and item.url and "mp.weixin.qq.com" not in item.url.lower():
            try:
                detail_html = self.fetcher.fetch_text(
                    item.url,
                    timeout=src_cfg.timeout_seconds,
                    headers=src_cfg.headers,
                )
                d_text, d_wechat, d_imgs = parse_detail_html(detail_html, base_url=item.url)
                if d_text:
                    detail_parts.append(d_text)
                for w in d_wechat:
                    if w not in discovered_wechat:
                        discovered_wechat.append(w)
                for im in d_imgs:
                    if im not in discovered_images:
                        discovered_images.append(im)
            except Exception:
                # Detail enrichment failure should not drop the announcement title/URL itself
                pass

        # Hop 3: Embedded public WeChat article penetration
        if src_cfg.follow_wechat and discovered_wechat:
            for w_url in discovered_wechat[:2]:
                try:
                    w_html = self.fetcher.fetch_text(
                        w_url,
                        timeout=src_cfg.timeout_seconds,
                        headers=src_cfg.headers,
                    )
                    article = self.wechat_extractor.parse(w_url, w_html)
                    wechat_followed += 1
                    if article.text:
                        detail_parts.append(article.text)
                    for im in article.image_urls:
                        if im not in discovered_images:
                            discovered_images.append(im)
                except Exception:
                    continue

        # Hop 4: 3x upscaled OCR for image-only notice tables
        ocr_parts: list[str] = []
        if src_cfg.enable_ocr and discovered_images:
            for img_url in discovered_images[: src_cfg.max_ocr_images]:
                try:
                    img_bytes, _ = self.fetcher.fetch_bytes(
                        img_url,
                        timeout=src_cfg.timeout_seconds,
                        headers=src_cfg.headers,
                    )
                    recognized = self.ocr_extractor.extract_text(
                        img_bytes,
                        scale=src_cfg.ocr_scale,
                    )
                    ocr_processed += 1
                    if recognized:
                        ocr_parts.append(recognized)
                except Exception:
                    continue

        item.wechat_urls = discovered_wechat
        item.image_urls = discovered_images
        if detail_parts:
            item.detail_text = "\n".join(detail_parts)
        if ocr_parts:
            item.ocr_text = "\n".join(ocr_parts)
        return wechat_followed, ocr_processed

    def _run_single_source(self, src_cfg: SourceConfig, dry_run: bool) -> SourceRunReport:
        meta = self.state.get_source_meta(src_cfg.id)
        if meta["consecutive_failures"] >= self.config.max_consecutive_failures:
            return SourceRunReport(
                source_id=src_cfg.id,
                source_name=src_cfg.name,
                ok=False,
                circuit_open=True,
                error=(
                    f"Circuit breaker open after {meta['consecutive_failures']} consecutive failures "
                    f"(last error: {meta['last_error']})"
                ),
            )

        try:
            plugin = self._source_overrides.get(src_cfg.id) or create_source_plugin(src_cfg.type)
            items = plugin.fetch_items(src_cfg, self.fetcher)
        except Exception as exc:
            if not dry_run:
                self.state.record_source_failure(src_cfg.id, str(exc))
            return SourceRunReport(
                source_id=src_cfg.id,
                source_name=src_cfg.name,
                ok=False,
                error=str(exc),
            )

        # First-run baseline initialization (zero alert flood for historical posts)
        if self.config.baseline_on_first_run and not meta["initialized"]:
            if not dry_run:
                for it in items:
                    self.state.mark_seen(src_cfg.id, it.uid, it.title, it.url)
                self.state.mark_source_success(src_cfg.id, initialized=True)
            return SourceRunReport(
                source_id=src_cfg.id,
                source_name=src_cfg.name,
                ok=True,
                baseline_initialized=True,
                fetched_count=len(items),
                new_count=0,
                matched_count=0,
                notified_count=0,
            )

        new_items = [it for it in items if not self.state.is_seen(src_cfg.id, it.uid)]
        matched_items: list[NoticeItem] = []
        total_wechat = 0
        total_ocr = 0

        for item in new_items:
            w_cnt, o_cnt = self._enrich_item(item, src_cfg)
            total_wechat += w_cnt
            total_ocr += o_cnt
            is_match, hits = self.rule_engine.evaluate(
                item,
                global_rule=self.config.global_rules,
                source_rule=src_cfg.rules,
            )
            if is_match:
                item.matched_keywords = hits
                matched_items.append(item)
            elif not dry_run:
                self.state.mark_seen(src_cfg.id, item.uid, item.title, item.url)

        notified_count = 0
        notify_errors: list[str] = []
        if matched_items and not dry_run:
            if self.notifiers:
                any_sent = False
                for notifier in self.notifiers:
                    try:
                        notifier.send(matched_items, source_name=src_cfg.name)
                        any_sent = True
                    except Exception as exc:
                        sensitive = (
                            [str(getattr(notifier, "url", ""))]
                            if getattr(notifier, "url", "")
                            else []
                        )
                        safe_err = sanitize_webhook_error(str(exc), sensitive)
                        notify_errors.append(f"{type(notifier).__name__}: {safe_err}")
                if any_sent:
                    notified_count = len(matched_items)
                    for item in matched_items:
                        self.state.mark_seen(src_cfg.id, item.uid, item.title, item.url)
            else:
                for item in matched_items:
                    self.state.mark_seen(src_cfg.id, item.uid, item.title, item.url)

        if not dry_run:
            if notify_errors and notified_count == 0:
                self.state.record_source_failure(src_cfg.id, "; ".join(notify_errors))
            else:
                self.state.mark_source_success(src_cfg.id, initialized=True)

        return SourceRunReport(
            source_id=src_cfg.id,
            source_name=src_cfg.name,
            ok=not (notify_errors and notified_count == 0),
            fetched_count=len(items),
            new_count=len(new_items),
            matched_count=len(matched_items),
            notified_count=notified_count,
            wechat_followed=total_wechat,
            ocr_images_processed=total_ocr,
            error="; ".join(notify_errors),
        )

    def run_once(self, dry_run: bool = False) -> CycleReport:
        """Run one isolated cycle across all enabled sources."""
        started = _utc_now_iso()
        reports: list[SourceRunReport] = []
        for src_cfg in self.config.sources:
            if not src_cfg.enabled:
                continue
            reports.append(self._run_single_source(src_cfg, dry_run=dry_run))
        return CycleReport(
            started_at=started,
            finished_at=_utc_now_iso(),
            dry_run=dry_run,
            source_reports=reports,
        )
