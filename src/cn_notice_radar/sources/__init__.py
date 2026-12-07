"""Built-in announcement source plugin registry."""

from __future__ import annotations

from .base import HttpFetcher, SourcePlugin, is_safe_http_url, validate_http_url
from .html_list import HtmlListSource, parse_detail_html
from .rss import RssSource

SOURCE_REGISTRY: dict[str, type[SourcePlugin]] = {
    "html_list": HtmlListSource,
    "rss": RssSource,
}


def create_source_plugin(source_type: str) -> SourcePlugin:
    cls = SOURCE_REGISTRY.get(source_type.lower())
    if cls is None:
        raise ValueError(f"Unsupported source type: {source_type!r}")
    return cls()


__all__ = [
    "HttpFetcher",
    "SourcePlugin",
    "HtmlListSource",
    "RssSource",
    "parse_detail_html",
    "create_source_plugin",
    "validate_http_url",
    "is_safe_http_url",
]
