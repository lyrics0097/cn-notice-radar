"""Public WeChat article (mp.weixin.qq.com) text & embedded image extractor.

Strictly handles publicly accessible article pages without any anti-bot bypass
or private session tokens.
"""

from __future__ import annotations

import html as html_lib
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

WECHAT_ARTICLE_URL_RE = re.compile(
    r"https?://mp\.weixin\.qq\.com/s(?:/[A-Za-z0-9_-]+|\?[^\s\"'<>]+)",
    flags=re.IGNORECASE,
)


def extract_wechat_urls(text: str) -> list[str]:
    """Find and normalize unique public mp.weixin.qq.com/s URLs in HTML or plain text."""
    unescaped = html_lib.unescape(text or "")
    matches = WECHAT_ARTICLE_URL_RE.findall(unescaped)
    cleaned: list[str] = []
    for url in matches:
        trimmed = url.rstrip(").,;\"'<>")
        if trimmed and trimmed not in cleaned:
            cleaned.append(trimmed)
    return cleaned


@dataclass
class WeChatArticleContent:
    url: str
    title: str = ""
    text: str = ""
    image_urls: list[str] = field(default_factory=list)


class _WeChatHtmlParser(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self._in_js_content = False
        self._js_content_depth = 0
        self.title_parts: list[str] = []
        self.content_parts: list[str] = []
        self.fallback_parts: list[str] = []
        self.image_urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        attr_map = dict(attrs)
        if t == "title":
            self._in_title = True
        if attr_map.get("id") == "js_content":
            self._in_js_content = True
            self._js_content_depth = 1
        elif self._in_js_content:
            self._js_content_depth += 1

        if t == "img":
            src = (attr_map.get("data-src") or attr_map.get("src") or "").strip()
            if src.startswith("//"):
                src = f"https:{src}"
            if src.startswith(("http://", "https://")) and not src.lower().endswith(
                (".ico", ".svg", ".gif")
            ):
                if src not in self.image_urls:
                    self.image_urls.append(src)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False
        if self._in_js_content:
            self._js_content_depth -= 1
            if self._js_content_depth <= 0:
                self._in_js_content = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = data.strip()
        if not cleaned:
            return
        if self._in_title:
            self.title_parts.append(cleaned)
        if self._in_js_content:
            self.content_parts.append(cleaned)
        else:
            self.fallback_parts.append(cleaned)


class WeChatArticleExtractor:
    """Extracts readable text and candidate notice-table images from public WeChat articles."""

    def parse(self, url: str, html_text: str) -> WeChatArticleContent:
        parser = _WeChatHtmlParser()
        parser.feed(html_text)
        body_lines = parser.content_parts if parser.content_parts else parser.fallback_parts
        return WeChatArticleContent(
            url=url,
            title=" ".join(parser.title_parts).strip(),
            text="\n".join(body_lines),
            image_urls=parser.image_urls,
        )
