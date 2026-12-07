"""CLI and YAML/JSON config sandbox end-to-end tests."""

from __future__ import annotations

import json
from pathlib import Path

from cn_notice_radar.cli import main as cli_main
from cn_notice_radar.config import load_config


def test_cli_init_and_doctor_in_sandbox(tmp_path: Path, capsys) -> None:
    cfg_file = tmp_path / "radar.yaml"

    rc_init = cli_main(["init", "--output", str(cfg_file)])
    assert rc_init == 0
    assert cfg_file.exists()

    # Second init without --force refuses to overwrite
    rc_dup = cli_main(["init", "--output", str(cfg_file)])
    assert rc_dup == 1

    # Config loads cleanly with env expansion
    cfg = load_config(cfg_file)
    assert len(cfg.sources) == 2
    assert cfg.baseline_on_first_run is True

    # Doctor command returns valid JSON diagnostics
    capsys.readouterr()
    rc_doc = cli_main(["doctor", "-c", str(cfg_file), "--json"])
    assert rc_doc == 0
    doc_payload = json.loads(capsys.readouterr().out)
    assert doc_payload["config_status"] == "valid"
    assert len(doc_payload["sources"]) == 2
    assert doc_payload["sources"][0]["id"] == "demo-admission-board"


def test_cli_check_once_with_zero_enabled_sources_json(tmp_path: Path, capsys) -> None:
    cfg_file = tmp_path / "minimal.json"
    cfg_file.write_text(
        json.dumps(
            {
                "state_db": str(tmp_path / "state.sqlite3"),
                "sources": [
                    {
                        "id": "paused-demo",
                        "name": "Paused Demo",
                        "type": "rss",
                        "url": "https://blog.example.org/rss.xml",
                        "enabled": False,
                    }
                ],
                "notifiers": [{"id": "c1", "type": "console", "enabled": True}],
            }
        ),
        encoding="utf-8",
    )
    rc = cli_main(["check", "--once", "-c", str(cfg_file), "--dry-run", "--json"])
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert report["dry_run"] is True
    assert report["source_reports"] == []


def test_cli_check_once_json_keeps_stdout_pure_with_console_notifier(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from cn_notice_radar.sources.base import HttpFetcher

    rss_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>2026 Summer Camp Open</title>
        <link>https://notice.example.edu.cn/camp-2026</link>
      </item>
    </channel></rss>
    """
    monkeypatch.setattr(
        HttpFetcher,
        "fetch_bytes",
        lambda self, url, timeout=15.0, headers=None: (rss_xml, "application/xml; charset=utf-8"),
    )

    cfg_file = tmp_path / "json_mode.json"
    cfg_file.write_text(
        json.dumps(
            {
                "state_db": str(tmp_path / "state.sqlite3"),
                "baseline_on_first_run": False,
                "global_rules": {"include_keywords": ["Summer Camp"]},
                "sources": [
                    {
                        "id": "demo-rss",
                        "name": "Demo RSS",
                        "type": "rss",
                        "url": "https://notice.example.edu.cn/rss.xml",
                        "fetch_detail": False,
                        "enabled": True,
                    }
                ],
                "notifiers": [{"id": "c1", "type": "console", "enabled": True}],
            }
        ),
        encoding="utf-8",
    )

    rc = cli_main(["check", "--once", "-c", str(cfg_file), "--json"])
    assert rc == 0
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report["source_reports"][0]["notified_count"] == 1
    assert "[RADAR MATCH]" in captured.err
    assert "[RADAR MATCH]" not in captured.out
