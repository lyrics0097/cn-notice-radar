"""Standard RSS 2.0 and Atom feed source plugin (pure Python stdlib)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..extractors.wechat import extract_wechat_urls
from ..models import NoticeItem, SourceConfig
from .base import HttpFetcher, SourcePlugin, stable_uid

_TAG_STRIP_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", _TAG_STRIP_RE.sub(" ", text or "")).strip()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


class RssSource(SourcePlugin):
    """Parses RSS 2.0 and Atom feeds into normalized NoticeItem entries."""

    def fetch_items(self, config: SourceConfig, fetcher: HttpFetcher) -> list[NoticeItem]:
        xml_text = fetcher.fetch_text(
            config.url,
            timeout=config.timeout_seconds,
            headers=config.headers,
        )
        root = ET.fromstring(xml_text)
        items: list[NoticeItem] = []

        # RSS 2.0: <rss><channel><item>
        rss_items = [el for el in root.iter() if _local_name(el.tag) == "item"]
        if rss_items:
            for node in rss_items[: config.max_items]:
                title = (node.findtext("title") or "").strip()
                link = (node.findtext("link") or "").strip()
                desc = node.findtext("description") or ""
                pub = (node.findtext("pubDate") or "").strip()
                guid = (node.findtext("guid") or "").strip()
                if not title and not link:
                    continue
                wechat_urls = extract_wechat_urls(f"{link}\n{desc}")
                items.append(
                    NoticeItem(
                        source_id=config.id,
                        uid=guid or stable_uid(config.id, link, title),
                        title=title or link,
                        url=link or config.url,
                        published_at=pub,
                        summary=_strip_html(desc),
                        wechat_urls=wechat_urls,
                    )
                )
            return items

        # Atom: <feed><entry>
        atom_entries = [el for el in root.iter() if _local_name(el.tag) == "entry"]
        for entry in atom_entries[: config.max_items]:
            title = ""
            link = ""
            summary = ""
            pub = ""
            entry_id = ""
            for child in entry:
                lname = _local_name(child.tag)
                if lname == "title":
                    title = (child.text or "").strip()
                elif lname == "link":
                    href = (child.attrib.get("href") or "").strip()
                    if href and (not link or child.attrib.get("rel", "alternate") == "alternate"):
                        link = href
                elif lname in {"summary", "content"} and not summary:
                    summary = child.text or ""
                elif lname in {"updated", "published"} and not pub:
                    pub = (child.text or "").strip()
                elif lname == "id":
                    entry_id = (child.text or "").strip()
            if not title and not link:
                continue
            wechat_urls = extract_wechat_urls(f"{link}\n{summary}")
            items.append(
                NoticeItem(
                    source_id=config.id,
                    uid=entry_id or stable_uid(config.id, link, title),
                    title=title or link,
                    url=link or config.url,
                    published_at=pub,
                    summary=_strip_html(summary),
                    wechat_urls=wechat_urls,
                )
            )
        return items
