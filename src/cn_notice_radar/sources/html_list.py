"""HTML list-page source plugin with automatic detail-page & WeChat link extraction."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urljoin

from ..extractors.wechat import extract_wechat_urls
from ..models import NoticeItem, SourceConfig
from .base import HttpFetcher, SourcePlugin, is_safe_http_url, stable_uid


class _LinkExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._in_a = False
        self._href = ""
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr_map = dict(attrs)
            href = (attr_map.get("href") or "").strip()
            if href and not href.lower().startswith(("javascript:", "mailto:", "#")):
                self._in_a = True
                self._href = href
                self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._in_a:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if text:
                self.links.append((self._href, text))
            self._in_a = False
            self._href = ""
            self._buf = []


class _VisibleHtmlParser(HTMLParser):
    """Extracts clean visible text, hyperlinks, and image URLs from an HTML detail page."""

    SKIP_TAGS = {"script", "style", "noscript", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self.text_parts: list[str] = []
        self.hrefs: list[str] = []
        self.img_srcs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        attr_map = dict(attrs)
        if t == "a":
            href = (attr_map.get("href") or "").strip()
            if href:
                self.hrefs.append(href)
        elif t == "img":
            src = (attr_map.get("data-src") or attr_map.get("src") or "").strip()
            if src and not src.startswith("data:"):
                self.img_srcs.append(src)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            cleaned = data.strip()
            if cleaned:
                self.text_parts.append(cleaned)


def parse_detail_html(html: str, base_url: str) -> tuple[str, list[str], list[str]]:
    """Return (visible_text, wechat_urls, image_urls) from an announcement detail page."""
    parser = _VisibleHtmlParser()
    parser.feed(html)
    visible_text = "\n".join(parser.text_parts)

    abs_hrefs = [
        resolved
        for h in parser.hrefs
        if is_safe_http_url(resolved := urljoin(base_url, h))
    ]
    wechat_urls = [
        u
        for u in extract_wechat_urls("\n".join([*abs_hrefs, html]))
        if is_safe_http_url(u)
    ]
    image_urls = list(
        dict.fromkeys(
            resolved
            for src in parser.img_srcs
            if src
            and not src.lower().endswith((".ico", ".svg"))
            and is_safe_http_url(resolved := urljoin(base_url, src))
        )
    )
    return visible_text, wechat_urls, image_urls


class HtmlListSource(SourcePlugin):
    """Scrapes public announcement links from an HTML listing page."""

    def fetch_items(self, config: SourceConfig, fetcher: HttpFetcher) -> list[NoticeItem]:
        html = fetcher.fetch_text(
            config.url,
            timeout=config.timeout_seconds,
            headers=config.headers,
        )
        parser = _LinkExtractor()
        parser.feed(html)

        items: list[NoticeItem] = []
        seen_urls: set[str] = set()
        for raw_href, title in parser.links:
            abs_url = urljoin(config.url, raw_href)
            if not is_safe_http_url(abs_url):
                continue
            if abs_url in seen_urls:
                continue
            if config.link_pattern and not re.search(config.link_pattern, abs_url):
                continue
            if config.exclude_link_pattern and re.search(config.exclude_link_pattern, abs_url):
                continue
            seen_urls.add(abs_url)
            items.append(
                NoticeItem(
                    source_id=config.id,
                    uid=stable_uid(config.id, abs_url, title),
                    title=title,
                    url=abs_url,
                    wechat_urls=extract_wechat_urls(abs_url),
                )
            )
            if len(items) >= config.max_items:
                break
        return items
