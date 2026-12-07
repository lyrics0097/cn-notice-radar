"""Command-line interface for cn-notice-radar."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
import time
from dataclasses import asdict
from pathlib import Path

from . import __version__
from .config import DEFAULT_YAML_TEMPLATE, load_config
from .engine import RadarEngine
from .state import SQLiteStateStore


def _cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.output)
    if target.exists() and not args.force:
        print(f"[SKIP] Config already exists: {target} (use --force to overwrite)")
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(DEFAULT_YAML_TEMPLATE, encoding="utf-8")
    print(f"[OK] Generated starter config at: {target}")
    return 0


def _print_cycle_summary(report_dict: dict[str, object], as_json: bool) -> None:
    if as_json:
        print(json.dumps(report_dict, ensure_ascii=False, indent=2))
        return
    print(
        f"=== CN-Notice-Radar Cycle ({report_dict['started_at']} -> {report_dict['finished_at']}) ==="
    )
    for sr in report_dict["source_reports"]:  # type: ignore[index]
        status = "OK" if sr["ok"] else ("CIRCUIT_OPEN" if sr["circuit_open"] else "ERROR")
        tag = " [BASELINE]" if sr["baseline_initialized"] else ""
        print(
            f"  [{status}]{tag} {sr['source_id']} ({sr['source_name']}): "
            f"fetched={sr['fetched_count']} new={sr['new_count']} "
            f"matched={sr['matched_count']} notified={sr['notified_count']} "
            f"wechat={sr['wechat_followed']} ocr={sr['ocr_images_processed']}"
        )
        if sr["error"]:
            print(f"    error: {sr['error']}")


def _cmd_check(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    engine = RadarEngine(cfg, console_stream=sys.stderr if args.json else None)
    report = engine.run_once(dry_run=args.dry_run)
    _print_cycle_summary(asdict(report), as_json=args.json)
    return 0 if report.all_ok or report.any_ok or not report.source_reports else 1


def _cmd_watch(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    interval = args.interval if args.interval is not None else cfg.poll_interval_seconds
    engine = RadarEngine(cfg, console_stream=sys.stderr if args.json else None)
    cycle = 0
    try:
        while True:
            cycle += 1
            report = engine.run_once(dry_run=args.dry_run)
            _print_cycle_summary(asdict(report), as_json=args.json)
            if args.max_cycles > 0 and cycle >= args.max_cycles:
                break
            time.sleep(max(1, interval))
    except KeyboardInterrupt:
        print("\n[STOP] Radar watch interrupted by user.")
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    checks = {
        "version": __version__,
        "python": sys.version.split()[0],
        "pyyaml_installed": importlib.util.find_spec("yaml") is not None,
        "pillow_installed": importlib.util.find_spec("PIL") is not None,
        "pytesseract_installed": importlib.util.find_spec("pytesseract") is not None,
        "paddleocr_installed": importlib.util.find_spec("paddleocr") is not None,
        "tesseract_binary": shutil.which("tesseract") or "",
        "config_status": "not_provided",
        "sources": [],
    }
    if args.config:
        cfg_path = Path(args.config)
        if not cfg_path.exists():
            checks["config_status"] = f"missing:{cfg_path}"
        else:
            cfg = load_config(cfg_path)
            checks["config_status"] = "valid"
            db_file = Path(cfg.state_db)
            metas = (
                {m["source_id"]: m for m in SQLiteStateStore(db_file).list_source_metas()}
                if db_file.exists()
                else {}
            )
            for src in cfg.sources:
                m = metas.get(src.id, {})
                checks["sources"].append(
                    {
                        "id": src.id,
                        "type": src.type,
                        "enabled": src.enabled,
                        "initialized": bool(m.get("initialized", False)),
                        "consecutive_failures": int(m.get("consecutive_failures", 0)),
                        "circuit_open": int(m.get("consecutive_failures", 0))
                        >= cfg.max_consecutive_failures,
                    }
                )

    if args.json:
        print(json.dumps(checks, ensure_ascii=False, indent=2))
    else:
        print(f"CN-Notice-Radar Doctor v{checks['version']} (Python {checks['python']})")
        print(f"  PyYAML      : {'OK' if checks['pyyaml_installed'] else 'MISSING'}")
        print(f"  Pillow      : {'OK' if checks['pillow_installed'] else 'OPTIONAL (needed for 3x OCR)'}")
        print(f"  pytesseract : {'OK' if checks['pytesseract_installed'] else 'OPTIONAL'}")
        print(f"  tesseract   : {checks['tesseract_binary'] or 'NOT FOUND IN PATH (optional)'}")
        print(f"  Config      : {checks['config_status']}")
        for s in checks["sources"]:
            state_lbl = "CIRCUIT_OPEN" if s["circuit_open"] else ("READY" if s["initialized"] else "PENDING_BASELINE")
            print(f"  Source [{s['id']}] ({s['type']}): enabled={s['enabled']} state={state_lbl} failures={s['consecutive_failures']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cn-notice-radar",
        description="Dual-track Chinese announcement radar with 4-hop WeChat + 3x OCR penetration.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Generate a starter YAML configuration file.")
    p_init.add_argument("-o", "--output", default="radar.yaml", help="Target config file path.")
    p_init.add_argument("--force", action="store_true", help="Overwrite if file already exists.")
    p_init.set_defaults(func=_cmd_init)

    p_check = sub.add_parser("check", help="Run a single monitoring check cycle.")
    p_check.add_argument("-c", "--config", default="radar.yaml", help="Path to YAML/JSON config.")
    p_check.add_argument("--once", action="store_true", help="Explicitly execute one cycle and exit.")
    p_check.add_argument("--dry-run", action="store_true", help="Fetch and evaluate without mutating state or notifying.")
    p_check.add_argument("--json", action="store_true", help="Output structured JSON cycle report.")
    p_check.set_defaults(func=_cmd_check)

    p_watch = sub.add_parser("watch", help="Run continuous low-overhead polling daemon.")
    p_watch.add_argument("-c", "--config", default="radar.yaml", help="Path to YAML/JSON config.")
    p_watch.add_argument("--interval", type=int, default=None, help="Override polling interval in seconds.")
    p_watch.add_argument("--max-cycles", type=int, default=0, help="Stop after N cycles (0 means run indefinitely).")
    p_watch.add_argument("--dry-run", action="store_true", help="Evaluate without mutating state or sending alerts.")
    p_watch.add_argument("--json", action="store_true", help="Output JSON per cycle.")
    p_watch.set_defaults(func=_cmd_watch)

    p_doc = sub.add_parser("doctor", help="Inspect optional OCR dependencies, config validity, and circuit breakers.")
    p_doc.add_argument("-c", "--config", default="", help="Optional config path to validate.")
    p_doc.add_argument("--json", action="store_true", help="Output structured JSON diagnostics.")
    p_doc.set_defaults(func=_cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
