"""Data models for cn-notice-radar."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FilterRule:
    include_keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    include_regex: list[str] = field(default_factory=list)
    exclude_regex: list[str] = field(default_factory=list)
    match_in_ocr: bool = True


@dataclass
class NoticeItem:
    source_id: str
    uid: str
    title: str
    url: str
    published_at: str = ""
    summary: str = ""
    detail_text: str = ""
    wechat_urls: list[str] = field(default_factory=list)
    image_urls: list[str] = field(default_factory=list)
    ocr_text: str = ""
    matched_keywords: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def searchable_text(self, include_ocr: bool = True) -> str:
        parts = [self.title, self.summary, self.detail_text]
        if include_ocr and self.ocr_text:
            parts.append(self.ocr_text)
        return "\n".join(p for p in parts if p)


@dataclass
class SourceConfig:
    id: str
    name: str
    type: str  # "html_list" | "rss"
    url: str
    enabled: bool = True
    link_pattern: str = ""
    exclude_link_pattern: str = ""
    max_items: int = 20
    fetch_detail: bool = True
    follow_wechat: bool = True
    enable_ocr: bool = False
    ocr_scale: float = 3.0
    max_ocr_images: int = 3
    timeout_seconds: float = 15.0
    headers: dict[str, str] = field(default_factory=dict)
    rules: FilterRule = field(default_factory=FilterRule)


@dataclass
class NotifierConfig:
    id: str
    type: str  # "console" | "webhook" | "smtp_email"
    enabled: bool = True
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class RadarConfig:
    state_db: str = ".radar_state.sqlite3"
    baseline_on_first_run: bool = True
    max_consecutive_failures: int = 5
    poll_interval_seconds: int = 600
    ocr_engine: str = "tesseract"  # "tesseract" | "paddleocr" | "none"
    ocr_lang: str = "chi_sim+eng"
    global_rules: FilterRule = field(default_factory=FilterRule)
    sources: list[SourceConfig] = field(default_factory=list)
    notifiers: list[NotifierConfig] = field(default_factory=list)


@dataclass
class SourceRunReport:
    source_id: str
    source_name: str
    ok: bool
    baseline_initialized: bool = False
    circuit_open: bool = False
    fetched_count: int = 0
    new_count: int = 0
    matched_count: int = 0
    notified_count: int = 0
    wechat_followed: int = 0
    ocr_images_processed: int = 0
    error: str = ""


@dataclass
class CycleReport:
    started_at: str
    finished_at: str
    dry_run: bool
    source_reports: list[SourceRunReport] = field(default_factory=list)

    @property
    def all_ok(self) -> bool:
        return all(r.ok for r in self.source_reports)

    @property
    def any_ok(self) -> bool:
        return any(r.ok for r in self.source_reports)

    @property
    def total_matched(self) -> int:
        return sum(r.matched_count for r in self.source_reports)

    @property
    def total_notified(self) -> int:
        return sum(r.notified_count for r in self.source_reports)
