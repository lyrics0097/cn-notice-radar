"""Webhook notifier supporting Feishu, DingTalk, WeCom, and generic JSON endpoints."""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Any, Callable, Iterable
from urllib.parse import urlparse

from ..models import NoticeItem
from ..sources.base import validate_http_url
from .base import NotifierPlugin

_URL_IN_TEXT_RE = re.compile(r"https?://[^\s'\"<>]+", flags=re.IGNORECASE)


def redact_webhook_url(url: str) -> str:
    """Mask path tokens, credentials, and query parameters in a webhook URL."""
    parsed = urlparse((url or "").strip())
    if not parsed.scheme or not parsed.netloc:
        return "<redacted-url>"
    host_part = parsed.hostname or parsed.netloc
    if parsed.port:
        host_part = f"{host_part}:{parsed.port}"
    masked_path = "/<redacted>" if parsed.path and parsed.path != "/" else ""
    masked_query = "?<redacted>" if parsed.query else ""
    return f"{parsed.scheme}://{host_part}{masked_path}{masked_query}"


def sanitize_webhook_error(message: str, sensitive_urls: Iterable[str] = ()) -> str:
    """Remove secret webhook path/query tokens from exception strings before logging."""
    redacted = message or ""
    for raw_url in sensitive_urls:
        clean_url = (raw_url or "").strip()
        if not clean_url:
            continue
        replacement = redact_webhook_url(clean_url)
        redacted = redacted.replace(clean_url, replacement)
        parsed = urlparse(clean_url)
        if parsed.query:
            redacted = redacted.replace(parsed.query, "<redacted>")
        if parsed.path and len(parsed.path) > 4:
            redacted = redacted.replace(parsed.path, "/<redacted>")
    redacted = _URL_IN_TEXT_RE.sub(lambda m: redact_webhook_url(m.group(0)), redacted)
    return redacted


def build_webhook_payload(
    provider: str,
    items: list[NoticeItem],
    source_name: str,
) -> dict[str, Any]:
    """Construct provider-specific JSON payload."""
    lines = [f"[CN-Notice-Radar] {source_name} ({len(items)} new match(es))"]
    for idx, item in enumerate(items, start=1):
        kws = ", ".join(item.matched_keywords) or "*"
        lines.append(f"{idx}. {item.title}\n   Link: {item.url}\n   Hits: {kws}")
        if item.wechat_urls:
            lines.append(f"   WeChat: {item.wechat_urls[0]}")
    text_body = "\n".join(lines)

    p = provider.lower()
    if p == "feishu":
        return {"msg_type": "text", "content": {"text": text_body}}
    if p == "dingtalk":
        return {
            "msgtype": "markdown",
            "markdown": {
                "title": f"CN-Notice-Radar: {source_name}",
                "text": text_body,
            },
        }
    if p == "wecom":
        return {"msgtype": "markdown", "markdown": {"content": text_body}}

    return {
        "source": source_name,
        "count": len(items),
        "items": [
            {
                "title": i.title,
                "url": i.url,
                "matched_keywords": i.matched_keywords,
                "wechat_urls": i.wechat_urls,
                "ocr_excerpt": i.ocr_text[:200],
            }
            for i in items
        ],
    }


class WebhookNotifier(NotifierPlugin):
    """Posts matched notices to Feishu / DingTalk / WeCom / generic JSON webhooks."""

    def __init__(
        self,
        url: str,
        provider: str = "generic",
        timeout_seconds: float = 10.0,
        urlopen_fn: Callable[..., object] | None = None,
    ) -> None:
        if not url:
            raise ValueError("WebhookNotifier requires a non-empty 'url'.")
        self.url = validate_http_url(url)
        self.provider = provider
        self.timeout_seconds = timeout_seconds
        self._urlopen = urlopen_fn or urllib.request.urlopen

    def send(self, items: list[NoticeItem], source_name: str) -> None:
        if not items:
            return
        safe_url = validate_http_url(self.url)
        payload = build_webhook_payload(self.provider, items, source_name)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url=safe_url,
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        try:
            with self._urlopen(req, timeout=self.timeout_seconds) as resp:  # type: ignore[operator]
                resp.read()
        except Exception as exc:
            clean_msg = sanitize_webhook_error(str(exc), [safe_url])
            raise RuntimeError(
                f"Webhook delivery failed ({self.provider} {redact_webhook_url(safe_url)}): {clean_msg}"
            ) from None
