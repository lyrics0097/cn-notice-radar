"""Console / terminal notifier plugin."""

from __future__ import annotations

import sys
from typing import TextIO

from ..models import NoticeItem
from .base import NotifierPlugin


class ConsoleNotifier(NotifierPlugin):
    """Formats matched announcements clearly to stdout (or a custom stream)."""

    def __init__(self, stream: TextIO | None = None) -> None:
        self.stream = stream or sys.stdout

    def send(self, items: list[NoticeItem], source_name: str) -> None:
        for item in items:
            kw_str = ", ".join(item.matched_keywords) if item.matched_keywords else "*"
            print(f"[RADAR MATCH] [{source_name}] {item.title}", file=self.stream)
            print(f"  URL     : {item.url}", file=self.stream)
            print(f"  Keywords: {kw_str}", file=self.stream)
            if item.wechat_urls:
                print(f"  WeChat  : {item.wechat_urls[0]}", file=self.stream)
            if item.ocr_text:
                snippet = " ".join(item.ocr_text.split())[:120]
                print(f"  OCR Hit : {snippet}", file=self.stream)
