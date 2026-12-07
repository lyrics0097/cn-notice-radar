"""Webhook notifier supporting Feishu, DingTalk, WeCom, and generic JSON endpoints."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Callable

from ..models import NoticeItem
from .base import NotifierPlugin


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
        self.url = url
        self.provider = provider
        self.timeout_seconds = timeout_seconds
        self._urlopen = urlopen_fn or urllib.request.urlopen

    def send(self, items: list[NoticeItem], source_name: str) -> None:
        if not items:
            return
        payload = build_webhook_payload(self.provider, items, source_name)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url=self.url,
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with self._urlopen(req, timeout=self.timeout_seconds) as resp:  # type: ignore[operator]
            resp.read()
