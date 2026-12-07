"""Base abstractions for HTTP fetching and source plugins."""

from __future__ import annotations

import hashlib
import re
import urllib.request
from abc import ABC, abstractmethod
from typing import Callable
from urllib.parse import urlparse

from ..models import NoticeItem, SourceConfig

DEFAULT_USER_AGENT = "cn-notice-radar/0.1 (+https://github.com/lyrics0097/cn-notice-radar)"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024  # 10 MB safety cap
ALLOWED_HTTP_SCHEMES = frozenset({"http", "https"})
_CHARSET_RE = re.compile(r"charset=([A-Za-z0-9_-]+)", flags=re.IGNORECASE)
_META_CHARSET_RE = re.compile(
    rb"<meta[^>]+charset=[\"']?([A-Za-z0-9_-]+)", flags=re.IGNORECASE
)


def validate_http_url(url: str) -> str:
    """Validate that a URL strictly uses http:// or https:// with a non-empty host."""
    candidate = (url or "").strip()
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in ALLOWED_HTTP_SCHEMES or not parsed.netloc:
        raise ValueError(
            f"Unsupported or invalid URL scheme (only http/https allowed): {candidate!r}"
        )
    return candidate


def is_safe_http_url(url: str) -> bool:
    """Return True if URL uses http:// or https:// with a non-empty host."""
    try:
        validate_http_url(url)
        return True
    except ValueError:
        return False


def decode_html_bytes(raw: bytes, content_type: str = "") -> str:
    """Decode Chinese & UTF-8 web pages reliably without mojibake."""
    candidates: list[str] = []
    if content_type:
        m = _CHARSET_RE.search(content_type)
        if m:
            candidates.append(m.group(1))
    m_meta = _META_CHARSET_RE.search(raw[:4096])
    if m_meta:
        try:
            candidates.append(m_meta.group(1).decode("ascii", errors="ignore"))
        except Exception:
            pass
    candidates.extend(["utf-8", "gb18030", "gbk"])

    seen: set[str] = set()
    for enc in candidates:
        norm = enc.strip().lower()
        if not norm or norm in seen:
            continue
        seen.add(norm)
        try:
            return raw.decode(norm)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def stable_uid(source_id: str, url: str, title: str) -> str:
    basis = f"{source_id}|{url.strip()}|{title.strip()}".encode("utf-8")
    return hashlib.sha256(basis).hexdigest()[:20]


class HttpFetcher:
    """Standard-library HTTP fetcher with injectable urlopen for offline behavioral tests."""

    def __init__(
        self,
        urlopen_fn: Callable[..., object] | None = None,
        user_agent: str = DEFAULT_USER_AGENT,
        max_bytes: int = MAX_RESPONSE_BYTES,
    ) -> None:
        self._urlopen = urlopen_fn or urllib.request.urlopen
        self.user_agent = user_agent
        self.max_bytes = max_bytes

    def fetch_bytes(
        self,
        url: str,
        timeout: float = 15.0,
        headers: dict[str, str] | None = None,
    ) -> tuple[bytes, str]:
        safe_url = validate_http_url(url)
        req_headers = {"User-Agent": self.user_agent}
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(url=safe_url, headers=req_headers, method="GET")
        with self._urlopen(req, timeout=timeout) as resp:  # type: ignore[operator]
            raw = resp.read(self.max_bytes + 1)
            if len(raw) > self.max_bytes:
                raw = raw[: self.max_bytes]
            content_type = ""
            if hasattr(resp, "headers") and resp.headers is not None:
                content_type = str(resp.headers.get("Content-Type", ""))
            return raw, content_type

    def fetch_text(
        self,
        url: str,
        timeout: float = 15.0,
        headers: dict[str, str] | None = None,
    ) -> str:
        raw, content_type = self.fetch_bytes(url, timeout=timeout, headers=headers)
        return decode_html_bytes(raw, content_type=content_type)


class SourcePlugin(ABC):
    """Abstract base class for pluggable announcement sources."""

    @abstractmethod
    def fetch_items(self, config: SourceConfig, fetcher: HttpFetcher) -> list[NoticeItem]:
        """Return candidate announcements from this source."""
