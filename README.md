<div align="center">

# CN-Notice-Radar（中文公告穿透雷达）

**专为中文信息生态打造的双轨故障隔离公告雷达引擎**  
自动穿透 **官网列表页 → 详情页外链 → 微信公众号公开推文 → 3x 放大纯图榜单 OCR**，自带零外网副作用「离线行为级质量门禁」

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
> 本项目基于 MIT 协议 **按现状发布（Released As-Is）**，面向开源社区提供轻量化、可自托管与二次开发的参考实现。Issues / Discussions / Wiki 均保持静默关闭；欢迎直接 Fork 按需定制。合规使用边界请参阅 [SECURITY.md](SECURITY.md)。

---

## 为什么传统监控工具在中文公告场景频频失效？

通用网页变更监控工具（如 `changedetection.io`）在监控国内**高校保研夏令营 / 考研调剂复试名单、大厂校招提前批、国家奖学金、政府招考与国补公告**时，常遇到四大典型痛点：

1. **四级嵌套断链**：官网列表页只给一个标题 → 点进详情页只有一句“详见公众号通知” → 跳转到 `mp.weixin.qq.com` 公开推文 → 名单全藏在**纯图片表格长图**里；
2. **老旧页面 GBK/GB18030 乱码**：大量高校/机构官网仍采用 GBK 编码，直接 UTF-8 解码导致关键词匹配全面漏报；
3. **单点故障拖死全局**：一个不稳定站点超时或返回 500，导致同批次其余正常信源卡死；
4. **首次运行炸群轰炸**：刚配好监控一启动，瞬间把过去半年的 20 条历史旧公告全推送到飞书/邮箱。

`cn-notice-radar` 用极简 Python 工程架构一次性根治上述 4 个痛点。

---

## 核心架构：双轨故障隔离 + 四级嵌套穿透流水线

```mermaid
flowchart LR
    subgraph DualTrack["双轨物理故障隔离采集 (单源超时绝不阻塞其他源)"]
        S1["HtmlListSource\n官网列表页增量"]
        S2["RssSource\nRSS 2.0 / Atom"]
    end

    subgraph Penetrate["四级自动穿透与内容提取"]
        H2["Hop 2: 详情页清洗\nUTF-8/GB18030 自适应解码"]
        H3["Hop 3: 公开微信推文穿透\nmp.weixin.qq.com js_content"]
        H4["Hop 4: 3x 双三次放大 OCR\nTesseract / PaddleOCR 插件"]
    end

    subgraph Guard["稳态防轰炸与规则中枢"]
        B1["SQLite 幂等去重 +\n首跑基线防轰炸 + 失败熔断"]
        R1["RuleEngine\n白名单 / 黑名单 / 正则"]
    end

    subgraph Notify["多通道防循环推送"]
        N1["Console 终端摘要"]
        N2["Webhook\n飞书 / 钉钉 / 企微 / JSON"]
        N3["SMTP 邮件\n自带 X-Radar-Auto: true"]
    end

    S1 --> B1
    S2 --> B1
    B1 --> H2 --> H3 --> H4 --> R1
    R1 --> N1
    R1 --> N2
    R1 --> N3
```

---

## 核心特性

- **双轨插件化采集与物理故障隔离**：内置 `HtmlListSource` 与 `RssSource`（纯标准库 `html.parser` + `xml.etree`），每路信源独立异常隔离 + 连续失败自动熔断（`max_consecutive_failures`）。
- **四级嵌套自动穿透**：`列表/RSS 增量 → 详情页正文提取 → 内嵌公开公众号推文 (mp.weixin.qq.com) 解析 → 纯图榜单 3x 双三次放大 + 可插拔 OCR（Tesseract / PaddleOCR / 自定义后端）`。
- **首跑基线防轰炸 & SQLite 幂等去重**：`baseline_on_first_run: true` 在首次运行时静默建立历史基线（零推送），后续仅对真实新增公告执行穿透与提醒，重复巡检零重发。
- **多通道推送与邮件防循环头**：原生适配 **飞书 / 钉钉 / 企业微信 / 通用 JSON Webhook** 及 **SMTP 邮件**（自动注入 `X-Radar-Auto: true` 与 `Auto-Submitted: auto-generated`，杜绝与其他自动化邮件解析器产生死循环）。
- **零外网副作用「离线行为级确定性质量门禁」**：内置基于纯标准库 `unittest.mock` + `tempfile` 的端到端行为验收套件，无需联网、无需真实邮箱即可在 0.1 秒内验证基线防误报、四级穿透 + 3x 放大尺寸、双向单点故障隔离、熔断器、幂等防重与原始 MIME 邮件头。

---

## 30 秒快速上手

### 1. 安装

```bash
# 基础安装（仅依赖 PyYAML，零重型依赖）
pip install -e .

# 如需启用纯图榜单 3x 放大 OCR（可选）
pip install -e ".[ocr]"
# 或选用 PaddleOCR 后端：pip install -e ".[paddleocr]"
```

### 2. 生成配置并自检

```bash
# 生成开箱即用的双轨配置模板 radar.yaml
cn-notice-radar init -o radar.yaml

# 检查可选 OCR 环境、配置合法性与信源熔断状态
cn-notice-radar doctor -c radar.yaml
```

### 3. 精简 YAML 配置示例（详见 [examples/radar.yaml](examples/radar.yaml)）

```yaml
state_db: ".radar_state.sqlite3"
baseline_on_first_run: true
max_consecutive_failures: 5
ocr_engine: "tesseract"
ocr_lang: "chi_sim+eng"

global_rules:
  include_keywords: ["夏令营", "推免", "调剂", "提前批", "奖学金"]
  exclude_keywords: ["采购招标", "废标公告"]
  match_in_ocr: true

sources:
  - id: "grad-admission-demo"
    name: "研究生招生信息网（示例）"
    type: "html_list"
    url: "https://notice.example.edu.cn/admission/"
    link_pattern: '/admission/20\d{2}/'
    fetch_detail: true
    follow_wechat: true
    enable_ocr: true
    ocr_scale: 3.0

  - id: "tech-jobs-rss-demo"
    name: "技术与校招 RSS（示例）"
    type: "rss"
    url: "https://blog.example.org/rss.xml"

notifiers:
  - id: "console"
    type: "console"
    enabled: true
  - id: "feishu"
    type: "webhook"
    enabled: false
    provider: "feishu"
    url: "${RADAR_WEBHOOK_URL}"
```

### 4. 运行监控

```bash
# 单次巡检（适合 cron / GitHub Actions，详见 examples/github-actions-cron.yml）
cn-notice-radar check --once -c radar.yaml

# 仅演练评估（不落库、不发通知）
cn-notice-radar check --once -c radar.yaml --dry-run --json

# 低功耗常驻轮询守护（默认每 600 秒一轮）
cn-notice-radar watch -c radar.yaml --interval 600
```

---

## 工程亮点：零外网副作用「离线行为级确定性质量门禁」

监控与爬虫类项目最容易陷入“一跑单测就发真实请求/发真实邮件”的窘境。本项目内置的 [tests/test_behavior_quality_gate.py](tests/test_behavior_quality_gate.py) 演示了可复用于任意 Python 自动化项目的离线行为门禁范式：

```bash
pip install -e ".[dev,ocr]"
pytest -q
```

离线门禁自动验证以下 7 项运行时契约（0 外网流量）：
- `Step 1 → Step 2 → Step 3` 多阶段状态机：首跑基线静默 → 新增公告触发四级穿透 + 实测图片尺寸 3 倍放大 (`40x20 → 120x60`) + OCR 关键词命中 → 复跑严格幂等（零额外详情页/OCR 请求）；
- 双向单点故障注入：Track A 超时不影响 Track B 产出，反之亦然；
- 连续失败熔断器触发后跳过无效网络请求；
- `SMTP_SSL` 假服务端 + `email.message_from_bytes` 校验原始 MIME `X-Radar-Auto: true` 头部；
- 飞书 / 钉钉 / 企业微信 / 通用 JSON Webhook 负载结构验证。

---

## 合法合规边界

- 本工具**仅面向公开可访问的网页公告、RSS/Atom 订阅源及公开微信推文**；
- 严禁包含任何登录态破解、验证码绕过或反爬攻击模块；
- 凭证与 Webhook 地址统一通过 `${ENV_VAR}` 环境变量注入，请勿将真实密钥提交至仓库。

---

## 相关开源项目（Sister Repositories）

- [lyrics0097/stem-circuit-notes-skill](https://github.com/lyrics0097/stem-circuit-notes-skill) — 理工科期末满分自学与国标/IEEE 矢量电路图 Agent Skill
- [lyrics0097/cloud-gpu-agent-skills](https://github.com/lyrics0097/cloud-gpu-agent-skills) — 轻薄本免费云端 GPU 调度（Colab T4 / Kaggle T4×2）Agent Skills
- [lyrics0097/stem-lab-prep-guide-skill](https://github.com/lyrics0097/stem-lab-prep-guide-skill) — 电子电路实验课前预习实操手册与美化 A4 PDF 生成 Agent Skill

---

## License

[MIT License](LICENSE) © 2026 lyrics0097
