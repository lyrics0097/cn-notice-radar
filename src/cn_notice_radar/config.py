"""YAML/JSON configuration loader with safe ${ENV_VAR} expansion."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from .models import FilterRule, NotifierConfig, RadarConfig, SourceConfig

_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand_env(value: Any) -> Any:
    if isinstance(value, str):
        return _ENV_RE.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    return value


def _parse_rule(raw: dict[str, Any] | None) -> FilterRule:
    data = raw or {}
    return FilterRule(
        include_keywords=[str(x) for x in data.get("include_keywords", [])],
        exclude_keywords=[str(x) for x in data.get("exclude_keywords", [])],
        include_regex=[str(x) for x in data.get("include_regex", [])],
        exclude_regex=[str(x) for x in data.get("exclude_regex", [])],
        match_in_ocr=bool(data.get("match_in_ocr", True)),
    )


def load_config_dict(raw_data: dict[str, Any]) -> RadarConfig:
    data = _expand_env(raw_data)
    sources: list[SourceConfig] = []
    for idx, src in enumerate(data.get("sources", [])):
        if not isinstance(src, dict):
            continue
        sources.append(
            SourceConfig(
                id=str(src.get("id") or f"source_{idx + 1}"),
                name=str(src.get("name") or src.get("id") or f"Source {idx + 1}"),
                type=str(src.get("type", "html_list")).lower(),
                url=str(src["url"]),
                enabled=bool(src.get("enabled", True)),
                link_pattern=str(src.get("link_pattern", "")),
                exclude_link_pattern=str(src.get("exclude_link_pattern", "")),
                max_items=int(src.get("max_items", 20)),
                fetch_detail=bool(src.get("fetch_detail", True)),
                follow_wechat=bool(src.get("follow_wechat", True)),
                enable_ocr=bool(src.get("enable_ocr", False)),
                ocr_scale=float(src.get("ocr_scale", 3.0)),
                max_ocr_images=int(src.get("max_ocr_images", 3)),
                timeout_seconds=float(src.get("timeout_seconds", 15.0)),
                headers={str(k): str(v) for k, v in (src.get("headers") or {}).items()},
                rules=_parse_rule(src.get("rules")),
            )
        )

    notifiers: list[NotifierConfig] = []
    for idx, nf in enumerate(data.get("notifiers", [])):
        if not isinstance(nf, dict):
            continue
        ntype = str(nf.get("type", "console")).lower()
        opts = {k: v for k, v in nf.items() if k not in {"id", "type", "enabled"}}
        notifiers.append(
            NotifierConfig(
                id=str(nf.get("id") or f"{ntype}_{idx + 1}"),
                type=ntype,
                enabled=bool(nf.get("enabled", True)),
                options=opts,
            )
        )

    return RadarConfig(
        state_db=str(data.get("state_db", ".radar_state.sqlite3")),
        baseline_on_first_run=bool(data.get("baseline_on_first_run", True)),
        max_consecutive_failures=int(data.get("max_consecutive_failures", 5)),
        poll_interval_seconds=int(data.get("poll_interval_seconds", 600)),
        ocr_engine=str(data.get("ocr_engine", "tesseract")).lower(),
        ocr_lang=str(data.get("ocr_lang", "chi_sim+eng")),
        global_rules=_parse_rule(data.get("global_rules")),
        sources=sources,
        notifiers=notifiers,
    )


def load_config(path: str | Path) -> RadarConfig:
    cfg_path = Path(path)
    text = cfg_path.read_text(encoding="utf-8")
    if cfg_path.suffix.lower() == ".json":
        raw = json.loads(text)
    else:
        try:
            import yaml  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "PyYAML is required to load .yaml/.yml configs. Install with `pip install PyYAML`."
            ) from exc
        raw = yaml.safe_load(text) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Configuration root must be a mapping: {cfg_path}")
    return load_config_dict(raw)


DEFAULT_YAML_TEMPLATE = r"""# CN-Notice-Radar Configuration Template
# Keep secrets in environment variables (${ENV_VAR}); never commit real tokens or passwords.

state_db: ".radar_state.sqlite3"
baseline_on_first_run: true
max_consecutive_failures: 5
poll_interval_seconds: 600
ocr_engine: "tesseract"   # tesseract | paddleocr | none
ocr_lang: "chi_sim+eng"

global_rules:
  include_keywords:
    - "夏令营"
    - "推免"
    - "调剂"
    - "奖学金"
    - "公告"
  exclude_keywords:
    - "招标"
    - "废标"
  match_in_ocr: true

sources:
  - id: "demo-admission-board"
    name: "高校研究生招生公告栏（示例）"
    type: "html_list"
    url: "https://notice.example.edu.cn/admission/"
    enabled: true
    link_pattern: '/admission/20\d{2}/'
    max_items: 20
    fetch_detail: true
    follow_wechat: true
    enable_ocr: true
    ocr_scale: 3.0
    max_ocr_images: 3
    rules:
      include_keywords:
        - "复试名单"
        - "拟录取"

  - id: "demo-tech-rss"
    name: "技术与招聘动态 RSS（示例）"
    type: "rss"
    url: "https://blog.example.org/rss.xml"
    enabled: true
    max_items: 15
    fetch_detail: false
    follow_wechat: true
    enable_ocr: false

notifiers:
  - id: "terminal"
    type: "console"
    enabled: true

  - id: "feishu-bot"
    type: "webhook"
    enabled: false
    provider: "feishu"    # feishu | dingtalk | wecom | generic
    url: "${RADAR_WEBHOOK_URL}"

  - id: "mail-alert"
    type: "smtp_email"
    enabled: false
    host: "smtp.example.com"
    port: 465
    use_ssl: true
    username: "${RADAR_SMTP_USER}"
    password_env: "RADAR_SMTP_PASSWORD"
    sender: "${RADAR_SMTP_USER}"
    recipients:
      - "${RADAR_ALERT_TO}"
"""
