<div align="center">

# CN-Notice-Radar

**Dual-Track Fault-Isolated Chinese Announcement Radar Engine**  
4-Hop Penetration (**Official List → Detail Page → Public WeChat Article → 3x Upscaled Image OCR**) + Zero-Network Behavioral Quality Gate

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Tests](https://img.shields.io/badge/Quality%20Gate-Offline%20Behavioral%20Pytest-10B981.svg)](tests/test_behavior_quality_gate.py)
[![Policy](https://img.shields.io/badge/Maintenance-Released%20As--Is-slate.svg)](#maintenance-policy-released-as-is)

**[简体中文](README.md)** | **[English](README_EN.md)**

<br/>

![CN-Notice-Radar Preview](assets/social_preview.png)

</div>

---

> ### Maintenance Policy (Released As-Is)
> Released **as-is** under the MIT License for self-hosted deployment and reference. Issues, Discussions, and Wiki are intentionally disabled; feel free to fork and customize. See [SECURITY.md](SECURITY.md) for compliance boundaries.

---

## Why Standard Website Monitors Fail on Chinese Institutional Notices

General monitors (such as `changedetection.io`) frequently miss critical Chinese university admissions, scholarship rosters, graduate recruiting batches, and public notices due to four real-world friction points:

1. **4-Hop Nested Publishing**: Official list page → detail page containing an outbound link → public WeChat Official Account article (`mp.weixin.qq.com`) → **image-only roster tables** requiring upscaled OCR.
2. **Legacy GBK / GB18030 Encoding**: Many institutional portals still serve GBK HTML, causing naive UTF-8 scrapers to silently miss Chinese keywords.
3. **Cascading Single-Source Failures**: One slow or failing portal stalls an entire polling batch.
4. **First-Run Alert Floods**: Deploying a new monitor blasts dozens of historical notices on the very first cycle.

`cn-notice-radar` solves all four with a compact, dependency-light Python 3.10+ architecture.

---

## Architecture

```mermaid
flowchart LR
    subgraph DualTrack["Fault-Isolated Dual-Track Sources"]
        S1["HtmlListSource\nPublic HTML Boards"]
        S2["RssSource\nRSS 2.0 / Atom Feeds"]
    end

    subgraph Penetrate["4-Hop Penetration Pipeline"]
        H2["Hop 2: Detail Page\nUTF-8 / GB18030 Auto-Decode"]
        H3["Hop 3: Public WeChat Article\nmp.weixin.qq.com js_content"]
        H4["Hop 4: 3x Bicubic Image OCR\nPluggable Tesseract / PaddleOCR"]
    end

    subgraph Guard["Idempotency & Rules"]
        B1["SQLite Deduplication +\nFirst-Run Baseline + Circuit Breaker"]
        R1["RuleEngine\nInclude / Exclude / Regex"]
    end

    subgraph Notify["Multi-Channel Notifiers"]
        N1["Console Summary"]
        N2["Webhooks\nFeishu / DingTalk / WeCom / JSON"]
        N3["SMTP Email\nX-Radar-Auto: true"]
    end

    S1 --> B1
    S2 --> B1
    B1 --> H2 --> H3 --> H4 --> R1
    R1 --> N1
    R1 --> N2
    R1 --> N3
```

---

## Quick Start (30 Seconds)

```bash
# 1. Install core package (only requires PyYAML)
pip install -e .
# Optional 3x upscaled OCR support:
pip install -e ".[ocr]"

# 2. Generate starter config and inspect environment
cn-notice-radar init -o radar.yaml
cn-notice-radar doctor -c radar.yaml

# 3. Run one cycle (ideal for cron / GitHub Actions)
cn-notice-radar check --once -c radar.yaml

# 4. Or run as a lightweight polling daemon
cn-notice-radar watch -c radar.yaml --interval 600
```

See [examples/radar.yaml](examples/radar.yaml) and [examples/github-actions-cron.yml](examples/github-actions-cron.yml) for complete templates.

---

## Built-In Engineering Highlight: Zero-Network Behavioral Quality Gate

[tests/test_behavior_quality_gate.py](tests/test_behavior_quality_gate.py) uses only Python standard-library `unittest.mock`, `tempfile`, and `email` (plus Pillow for 3x resize checks) to deterministically prove runtime contracts offline in ~0.1s:

```bash
pip install -e ".[dev,ocr]"
pytest -q
```

Verified offline contracts:
- **First-run baseline silence** (0 notifications for historical items);
- **Full 4-hop penetration** (`HTML list → Detail → Public WeChat → 3x bicubic resize 40x20 -> 120x60 → OCR keyword match`);
- **Bidirectional fault isolation & circuit breaker**;
- **Strict idempotency** (zero duplicate alerts and zero redundant detail/OCR fetches);
- **Raw SMTP MIME audit** (`X-Radar-Auto: true`, `Auto-Submitted: auto-generated`) and multi-provider Webhook JSON payloads.

---

## Sister Repositories

- [lyrics0097/stem-circuit-notes-skill](https://github.com/lyrics0097/stem-circuit-notes-skill)
- [lyrics0097/cloud-gpu-agent-skills](https://github.com/lyrics0097/cloud-gpu-agent-skills)
- [lyrics0097/stem-lab-prep-guide-skill](https://github.com/lyrics0097/stem-lab-prep-guide-skill)

---

## License

[MIT License](LICENSE) © 2026 lyrics0097
