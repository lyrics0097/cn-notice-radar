"""Offline Behavioral Deterministic Quality Gate (Zero Network Side-Effects).

Uses only Python stdlib (`unittest.mock`, `tempfile`, `email`, `io`) + optional Pillow
to verify end-to-end runtime contracts:
  1. First-run baseline initialization prevents historical alert floods.
  2. 4-hop penetration: HTML list -> Detail page -> Public WeChat article -> 3x Upscaled OCR.
  3. Bidirectional fault isolation across dual tracks (HTML + RSS).
  4. Consecutive-failure circuit breaker prevents runaway retries.
  5. Idempotency guard eliminates duplicate notifications and redundant detail fetches.
  6. SMTP MIME header audit verifies `X-Radar-Auto: true` and `Auto-Submitted: auto-generated`.
  7. Webhook JSON payload verification for Feishu / DingTalk / WeCom / generic endpoints.
"""

from __future__ import annotations

import email
import io
import json
import ssl
import tempfile
import urllib.error
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from cn_notice_radar.engine import RadarEngine
from cn_notice_radar.extractors import CallableOcrBackend, ImageOcrExtractor
from cn_notice_radar.extractors.image_ocr import (
    MAX_UPSCALE_DIMENSION,
    MAX_UPSCALE_PIXELS,
    upscale_image_bytes,
)
from cn_notice_radar.models import FilterRule, NoticeItem, RadarConfig, SourceConfig
from cn_notice_radar.notifiers import ConsoleNotifier, SmtpEmailNotifier, WebhookNotifier
from cn_notice_radar.sources import (
    HtmlListSource,
    HttpFetcher,
    RssSource,
    parse_detail_html,
    validate_http_url,
)
from cn_notice_radar.state import SQLiteStateStore


class _FakeHttpResponse:
    def __init__(self, body: bytes, content_type: str = "text/html; charset=utf-8") -> None:
        self._body = body
        self.headers = {"Content-Type": content_type}

    def read(self, amt: int = -1) -> bytes:
        return self._body if amt < 0 else self._body[:amt]

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _make_tiny_png(width: int = 40, height: int = 20) -> bytes:
    img = Image.new("RGB", (width, height), color=(245, 245, 245))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_four_hop_penetration_baseline_and_idempotency() -> None:
    """Step 1: baseline silence -> Step 2: 4-hop WeChat + 3x OCR trigger -> Step 3: idempotent no-op."""
    phase = {"step": 1}
    requested_urls: list[str] = []
    ocr_received_sizes: list[tuple[int, int]] = []
    tiny_png = _make_tiny_png(40, 20)

    list_step1_html = """
    <html><body>
      <a href="/admission/2026/old-notice.html">2026年度常规招生简章</a>
    </body></html>
    """.encode("utf-8")

    list_step2_html = """
    <html><body>
      <a href="/admission/2026/old-notice.html">2026年度常规招生简章</a>
      <a href="/admission/2026/summer-camp.html">关于公布优秀大学生暑期活动通知</a>
    </body></html>
    """.encode("utf-8")

    detail_html = """
    <html><body>
      <h1>活动说明</h1>
      <p>详细名单请见官方公众号推文：</p>
      <a href="https://mp.weixin.qq.com/s/demo-camp-2026">点击查看公众号长图榜单</a>
    </body></html>
    """.encode("utf-8")

    wechat_html = """
    <html>
      <head><title>2026年暑期活动详情</title></head>
      <body>
        <div id="js_content">
          <p>请查阅下方图片公示表：</p>
          <img data-src="https://mmbiz.qpic.cn/demo/roster_table.png" />
        </div>
      </body>
    </html>
    """.encode("utf-8")

    def fake_urlopen(req: Any, timeout: float = 15.0) -> _FakeHttpResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        requested_urls.append(url)
        if url == "https://notice.example.edu.cn/admission/":
            return _FakeHttpResponse(list_step1_html if phase["step"] == 1 else list_step2_html)
        if url == "https://notice.example.edu.cn/admission/2026/summer-camp.html":
            return _FakeHttpResponse(detail_html)
        if url == "https://mp.weixin.qq.com/s/demo-camp-2026":
            return _FakeHttpResponse(wechat_html)
        if url == "https://mmbiz.qpic.cn/demo/roster_table.png":
            return _FakeHttpResponse(tiny_png, content_type="image/png")
        raise urllib.error.HTTPError(url, 404, "Not Found", hdrs=None, fp=None)

    def fake_ocr(img_bytes: bytes, lang: str) -> str:
        with Image.open(io.BytesIO(img_bytes)) as im:
            ocr_received_sizes.append(im.size)
        return "2026年度优秀大学生夏令营拟录取复试名单公示"

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "state.sqlite3"
        console_buf = io.StringIO()
        cfg = RadarConfig(
            state_db=str(db_path),
            baseline_on_first_run=True,
            global_rules=FilterRule(include_keywords=["复试名单"], match_in_ocr=True),
            sources=[
                SourceConfig(
                    id="edu-board",
                    name="演示高校公告栏",
                    type="html_list",
                    url="https://notice.example.edu.cn/admission/",
                    link_pattern=r"/admission/2026/",
                    fetch_detail=True,
                    follow_wechat=True,
                    enable_ocr=True,
                    ocr_scale=3.0,
                )
            ],
        )
        engine = RadarEngine(
            config=cfg,
            state_store=SQLiteStateStore(db_path),
            fetcher=HttpFetcher(urlopen_fn=fake_urlopen),
            ocr_extractor=ImageOcrExtractor(backend=CallableOcrBackend(fake_ocr)),
            notifiers=[ConsoleNotifier(stream=console_buf)],
        )

        # Step 1: First run builds silent baseline (0 notifications)
        r1 = engine.run_once()
        assert r1.all_ok
        assert r1.source_reports[0].baseline_initialized is True
        assert r1.source_reports[0].fetched_count == 1
        assert r1.total_notified == 0
        assert console_buf.getvalue() == ""

        # Step 2: New post triggers 4-hop penetration + 3x bicubic upscale + OCR keyword hit
        phase["step"] = 2
        r2 = engine.run_once()
        assert r2.all_ok
        sr2 = r2.source_reports[0]
        assert sr2.new_count == 1
        assert sr2.wechat_followed == 1
        assert sr2.ocr_images_processed == 1
        assert sr2.matched_count == 1
        assert sr2.notified_count == 1
        # Verify 3x upscaling (40x20 -> 120x60) happened before OCR backend
        assert ocr_received_sizes == [(120, 60)]
        assert "复试名单" in console_buf.getvalue()
        assert "mp.weixin.qq.com/s/demo-camp-2026" in console_buf.getvalue()

        # Step 3: Re-running with unchanged list is strictly idempotent (zero extra detail/OCR calls)
        before_calls = len(requested_urls)
        r3 = engine.run_once()
        assert r3.all_ok
        assert r3.source_reports[0].new_count == 0
        assert r3.total_notified == 0
        # Only 1 listing page GET happened; no detail/wechat/image fetches
        assert len(requested_urls) == before_calls + 1


def test_bidirectional_fault_isolation_and_circuit_breaker() -> None:
    """When track A times out, track B (RSS) still succeeds; repeated failures open A's breaker."""
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <title>Demo Feed</title>
      <item>
        <title>2026秋季校招提前批正式启动</title>
        <link>https://jobs.example.org/2026-fall</link>
        <guid>job-2026-fall</guid>
        <description>欢迎投递研发岗</description>
      </item>
    </channel></rss>
    """.encode("utf-8")

    fail_a = {"flag": True}
    fail_b = {"flag": False}
    a_calls = {"count": 0}

    def fake_urlopen(req: Any, timeout: float = 15.0) -> _FakeHttpResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "broken.example" in url:
            a_calls["count"] += 1
            if fail_a["flag"]:
                raise TimeoutError("Simulated upstream timeout on Track A")
            return _FakeHttpResponse(b"<html><body><a href='/n/1'>Notice</a></body></html>")
        if "rss.example" in url:
            if fail_b["flag"]:
                raise ConnectionError("Simulated outage on Track B")
            return _FakeHttpResponse(rss_xml, content_type="application/xml; charset=utf-8")
        raise AssertionError(f"Unexpected URL: {url}")

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "iso.sqlite3"
        cfg = RadarConfig(
            state_db=str(db_path),
            baseline_on_first_run=False,
            max_consecutive_failures=2,
            global_rules=FilterRule(include_keywords=["提前批"]),
            sources=[
                SourceConfig(
                    id="track-a",
                    name="Track A HTML",
                    type="html_list",
                    url="https://broken.example.cn/list",
                    fetch_detail=False,
                ),
                SourceConfig(
                    id="track-b",
                    name="Track B RSS",
                    type="rss",
                    url="https://rss.example.org/feed.xml",
                    fetch_detail=False,
                ),
            ],
        )
        buf = io.StringIO()
        engine = RadarEngine(
            config=cfg,
            state_store=SQLiteStateStore(db_path),
            fetcher=HttpFetcher(urlopen_fn=fake_urlopen),
            notifiers=[ConsoleNotifier(stream=buf)],
        )

        # Cycle 1: A fails, B succeeds and notifies
        c1 = engine.run_once()
        by_id_1 = {r.source_id: r for r in c1.source_reports}
        assert by_id_1["track-a"].ok is False
        assert by_id_1["track-b"].ok is True
        assert by_id_1["track-b"].notified_count == 1

        # Cycle 2: A fails a 2nd time -> reaches circuit breaker threshold
        c2 = engine.run_once()
        assert {r.source_id: r for r in c2.source_reports}["track-a"].ok is False

        # Cycle 3: A's circuit breaker is OPEN (no network call attempted for A), B still ok
        calls_before = a_calls["count"]
        c3 = engine.run_once()
        by_id_3 = {r.source_id: r for r in c3.source_reports}
        assert by_id_3["track-a"].circuit_open is True
        assert a_calls["count"] == calls_before
        assert by_id_3["track-b"].ok is True

        # Reverse direction: reset A, recover A, fail B -> A succeeds independently
        engine.state.reset_breaker("track-a")
        fail_a["flag"] = False
        fail_b["flag"] = True
        c4 = engine.run_once()
        by_id_4 = {r.source_id: r for r in c4.source_reports}
        assert by_id_4["track-a"].ok is True
        assert by_id_4["track-b"].ok is False


def test_smtp_email_mime_anti_loop_headers_and_webhook_payloads() -> None:
    """Verify raw SMTP MIME headers (`X-Radar-Auto: true`), TLS context, and multi-provider Webhook JSON."""
    sent_raw_emails: list[bytes] = []
    captured_contexts: list[Any] = []

    class FakeSmtpSsl:
        def __init__(
            self,
            host: str,
            port: int,
            timeout: float = 15.0,
            context: ssl.SSLContext | None = None,
        ) -> None:
            self.host = host
            self.port = port
            self.logged_in = False
            captured_contexts.append(("ssl", context))

        def __enter__(self) -> "FakeSmtpSsl":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def login(self, user: str, password: str) -> None:
            self.logged_in = True

        def send_message(self, msg: Any) -> None:
            sent_raw_emails.append(msg.as_bytes())

    class FakeSmtpStartTls:
        def __init__(self, host: str, port: int, timeout: float = 15.0) -> None:
            self.host = host
            self.port = port

        def __enter__(self) -> "FakeSmtpStartTls":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def starttls(self, context: ssl.SSLContext | None = None) -> None:
            captured_contexts.append(("starttls", context))

        def login(self, user: str, password: str) -> None:
            return None

        def send_message(self, msg: Any) -> None:
            sent_raw_emails.append(msg.as_bytes())

    posted_webhooks: list[tuple[str, dict[str, Any]]] = []

    def fake_webhook_urlopen(req: Any, timeout: float = 10.0) -> _FakeHttpResponse:
        posted_webhooks.append((req.full_url, json.loads(req.data.decode("utf-8"))))
        return _FakeHttpResponse(b'{"ok": true}', content_type="application/json")

    sample_items = [
        NoticeItem(
            source_id="s1",
            uid="u1",
            title="国家奖学金评审公示",
            url="https://notice.example.edu.cn/scholarship/1",
            wechat_urls=["https://mp.weixin.qq.com/s/demo-scholarship"],
            ocr_text="一等奖学金推荐名单",
            matched_keywords=["奖学金"],
        )
    ]

    mail_notifier = SmtpEmailNotifier(
        host="smtp.example.com",
        port=465,
        use_ssl=True,
        username="bot@example.com",
        password="fake-test-password",
        sender="bot@example.com",
        recipients=["alerts@example.com"],
        smtp_ssl_cls=FakeSmtpSsl,
    )
    mail_notifier.send(sample_items, source_name="奖学金通道")

    starttls_notifier = SmtpEmailNotifier(
        host="smtp.example.com",
        port=587,
        use_ssl=False,
        username="bot@example.com",
        password="fake-test-password",
        sender="bot@example.com",
        recipients=["alerts@example.com"],
        smtp_cls=FakeSmtpStartTls,
    )
    starttls_notifier.send(sample_items, source_name="奖学金通道")

    assert len(sent_raw_emails) == 2
    assert len(captured_contexts) == 2
    assert captured_contexts[0][0] == "ssl" and isinstance(captured_contexts[0][1], ssl.SSLContext)
    assert captured_contexts[1][0] == "starttls" and isinstance(
        captured_contexts[1][1], ssl.SSLContext
    )
    parsed = email.message_from_bytes(sent_raw_emails[0])
    assert parsed["X-Radar-Auto"] == "true"
    assert parsed["Auto-Submitted"] == "auto-generated"
    assert "奖学金通道" in str(email.header.make_header(email.header.decode_header(parsed["Subject"])))
    body_text = parsed.get_payload(decode=True).decode("utf-8")
    assert "国家奖学金评审公示" in body_text
    assert "mp.weixin.qq.com/s/demo-scholarship" in body_text

    for provider in ("feishu", "dingtalk", "wecom", "generic"):
        wh = WebhookNotifier(
            url=f"https://hooks.example.com/{provider}",
            provider=provider,
            urlopen_fn=fake_webhook_urlopen,
        )
        wh.send(sample_items, source_name="奖学金通道")

    assert len(posted_webhooks) == 4
    by_provider = {u.rsplit("/", 1)[-1]: body for u, body in posted_webhooks}
    assert by_provider["feishu"]["msg_type"] == "text"
    assert by_provider["dingtalk"]["msgtype"] == "markdown"
    assert by_provider["wecom"]["msgtype"] == "markdown"
    assert by_provider["generic"]["count"] == 1


def test_url_scheme_whitelist_blocks_non_http_and_filters_sources() -> None:
    """Reject file://, ftp://, javascript: across HttpFetcher, WebhookNotifier, HTML, and RSS."""
    urlopen_called = {"count": 0}

    def should_not_open(req: Any, timeout: float = 15.0) -> _FakeHttpResponse:
        urlopen_called["count"] += 1
        raise AssertionError(f"urlopen must never be called for blocked URL: {req}")

    fetcher = HttpFetcher(urlopen_fn=should_not_open)
    unsafe_urls = [
        "file:///etc/passwd",
        "file://C:/Windows/win.ini",
        "ftp://files.example.com/notice.txt",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "http:///missing-host",
    ]
    sample_item = NoticeItem(
        source_id="sec",
        uid="u-sec",
        title="Security Test",
        url="https://notice.example.edu.cn/ok",
    )

    for bad_url in unsafe_urls:
        with pytest.raises(ValueError):
            validate_http_url(bad_url)
        with pytest.raises(ValueError):
            fetcher.fetch_bytes(bad_url)
        with pytest.raises(ValueError):
            WebhookNotifier(url=bad_url, urlopen_fn=should_not_open)

    # Also enforce scheme validation in WebhookNotifier.send even if mutated after init
    wh = WebhookNotifier(url="https://hooks.example.com/ok", urlopen_fn=should_not_open)
    wh.url = "file:///etc/passwd"
    with pytest.raises(ValueError):
        wh.send([sample_item], source_name="sec")

    assert urlopen_called["count"] == 0

    # HTML list & detail parsers strip non-http(s) links and images
    mixed_list_html = b"""
    <html><body>
      <a href="file:///etc/passwd">Local Secret</a>
      <a href="ftp://files.example.com/a.pdf">FTP File</a>
      <a href="JAVASCRIPT:void(0)">JS Link</a>
      <a href="/notices/valid.html">Valid Notice</a>
    </body></html>
    """
    html_fetcher = HttpFetcher(urlopen_fn=lambda req, timeout=15.0: _FakeHttpResponse(mixed_list_html))
    html_cfg = SourceConfig(
        id="html-sec",
        name="HTML Sec",
        type="html_list",
        url="https://notice.example.edu.cn/list/",
    )
    html_items = HtmlListSource().fetch_items(html_cfg, html_fetcher)
    assert [it.url for it in html_items] == ["https://notice.example.edu.cn/notices/valid.html"]

    detail_html = """
    <html><body>
      <a href="file:///etc/shadow">Bad Link</a>
      <img src="file:///etc/passwd" />
      <img src="ftp://img.example.com/a.png" />
      <img src="/assets/roster.png" />
    </body></html>
    """
    _, _, detail_imgs = parse_detail_html(detail_html, base_url="https://notice.example.edu.cn/n/1")
    assert detail_imgs == ["https://notice.example.edu.cn/assets/roster.png"]

    # RSS 2.0 & Atom sources strip non-http(s) links
    mixed_rss = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item><title>Evil File</title><link>file:///etc/passwd</link></item>
      <item><title>Evil FTP</title><link>ftp://files.example.org/x</link></item>
      <item><title>Evil JS</title><link>javascript:alert(1)</link></item>
      <item><title>Safe Item</title><link>https://jobs.example.org/safe</link></item>
    </channel></rss>
    """
    rss_fetcher = HttpFetcher(
        urlopen_fn=lambda req, timeout=15.0: _FakeHttpResponse(mixed_rss, "application/xml")
    )
    rss_cfg = SourceConfig(id="rss-sec", name="RSS Sec", type="rss", url="https://jobs.example.org/rss")
    rss_items = RssSource().fetch_items(rss_cfg, rss_fetcher)
    assert [it.url for it in rss_items] == ["https://jobs.example.org/safe"]

    mixed_atom = b"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>Bad Atom</title><link href="file:///etc/hosts"/></entry>
      <entry><title>Good Atom</title><link href="https://jobs.example.org/atom-ok"/></entry>
    </feed>
    """
    atom_fetcher = HttpFetcher(
        urlopen_fn=lambda req, timeout=15.0: _FakeHttpResponse(mixed_atom, "application/xml")
    )
    atom_items = RssSource().fetch_items(rss_cfg, atom_fetcher)
    assert [it.url for it in atom_items] == ["https://jobs.example.org/atom-ok"]


def test_webhook_error_redaction_and_ocr_pixel_cap() -> None:
    """Verify webhook secret tokens never leak into errors/SQLite and OCR upscale enforces OOM caps."""
    secret_ding_url = "https://oapi.dingtalk.com/robot/send?access_token=SUPER_SECRET_DING_TOKEN_999"
    secret_feishu_url = "https://open.feishu.cn/open-apis/bot/v2/hook/FEISHU_SECRET_UUID_888"

    def failing_urlopen(req: Any, timeout: float = 10.0) -> _FakeHttpResponse:
        raise urllib.error.HTTPError(
            req.full_url, 403, f"Forbidden for {req.full_url}", hdrs=None, fp=None
        )

    rss_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>2026 Scholarship Notice</title>
        <link>https://notice.example.edu.cn/s/1</link>
      </item>
    </channel></rss>
    """

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "redact.sqlite3"
        cfg = RadarConfig(
            state_db=str(db_path),
            baseline_on_first_run=False,
            global_rules=FilterRule(include_keywords=["Scholarship"]),
            sources=[
                SourceConfig(
                    id="src-wh",
                    name="Webhook Redact Test",
                    type="rss",
                    url="https://notice.example.edu.cn/rss.xml",
                    fetch_detail=False,
                )
            ],
        )
        store = SQLiteStateStore(db_path)
        engine = RadarEngine(
            config=cfg,
            state_store=store,
            fetcher=HttpFetcher(
                urlopen_fn=lambda req, timeout=15.0: _FakeHttpResponse(rss_xml, "application/xml")
            ),
            notifiers=[
                WebhookNotifier(url=secret_ding_url, provider="dingtalk", urlopen_fn=failing_urlopen),
                WebhookNotifier(url=secret_feishu_url, provider="feishu", urlopen_fn=failing_urlopen),
            ],
        )
        report = engine.run_once()
        sr = report.source_reports[0]
        assert sr.ok is False
        assert "SUPER_SECRET_DING_TOKEN_999" not in sr.error
        assert "FEISHU_SECRET_UUID_888" not in sr.error
        assert "<redacted>" in sr.error

        meta = store.get_source_meta("src-wh")
        assert "SUPER_SECRET_DING_TOKEN_999" not in meta["last_error"]
        assert "FEISHU_SECRET_UUID_888" not in meta["last_error"]

    # OCR 3x upscale pixel cap test: 2500x2000 * 3 = 7500x6000 (45M px) -> capped safely
    large_png = _make_tiny_png(2500, 2000)
    capped_bytes = upscale_image_bytes(large_png, scale=3.0)
    with Image.open(io.BytesIO(capped_bytes)) as out_im:
        w, h = out_im.size
        assert max(w, h) <= MAX_UPSCALE_DIMENSION
        assert w * h <= MAX_UPSCALE_PIXELS
