#!/usr/bin/env python3
"""Generate a clean 1280x640 24-bit RGB, 0-metadata GitHub Social Preview banner.

Pure programmatic Pillow rendering (zero external assets, zero personal metadata).
"""

from __future__ import annotations

import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_dirs = [
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
        Path("/usr/share/fonts/truetype"),
        Path("/usr/share/fonts/opentype"),
        Path("/System/Library/Fonts"),
    ]
    for name in candidates:
        p = Path(name)
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
        for d in font_dirs:
            cand = d / name
            if cand.exists():
                return ImageFont.truetype(str(cand), size=size)
    return ImageFont.load_default()


def generate_social_preview(output_path: Path) -> None:
    W, H = 1280, 640
    img = Image.new("RGB", (W, H), (11, 16, 29))
    draw = ImageDraw.Draw(img)

    # Subtle dark blueprint grid background
    for x in range(0, W, 40):
        draw.line([(x, 0), (x, H)], fill=(19, 28, 48), width=1)
    for y in range(0, H, 40):
        draw.line([(0, y), (W, y)], fill=(19, 28, 48), width=1)

    # Soft radar concentric arcs in top-right corner
    cx, cy = 1140, 95
    for r, col in [(190, (20, 42, 68)), (135, (23, 56, 86)), (80, (28, 72, 108))]:
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=2)
    draw.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=(56, 189, 248))

    # Top accent bar
    draw.rectangle([0, 0, W, 6], fill=(56, 189, 248))
    draw.rectangle([W // 2, 0, W, 6], fill=(16, 185, 129))

    # Fonts
    f_title = _load_font(["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"], 46)
    f_sub = _load_font(["msyhbd.ttc", "msyh.ttc", "simhei.ttf", "DejaVuSans.ttf"], 22)
    f_pill = _load_font(["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"], 15)
    f_sec = _load_font(["msyhbd.ttc", "msyh.ttc", "DejaVuSans-Bold.ttf"], 18)
    f_body = _load_font(["msyh.ttc", "simhei.ttf", "DejaVuSans.ttf"], 15)
    f_mono = _load_font(["consola.ttf", "DejaVuSansMono.ttf"], 14)
    f_mono_b = _load_font(["consolab.ttf", "consola.ttf", "DejaVuSansMono-Bold.ttf"], 15)

    # Header block
    draw.rounded_rectangle([48, 34, 246, 66], radius=14, fill=(14, 52, 74), outline=(56, 189, 248), width=1)
    draw.text((64, 41), "OPEN SOURCE  |  MIT", fill=(125, 211, 252), font=f_pill)

    draw.text((48, 78), "CN-Notice-Radar", fill=(248, 250, 252), font=f_title)
    draw.text(
        (48, 134),
        "中文生态双轨公告雷达 · 四级穿透（官网 -> 详情 -> 公众号 -> 3x 图片OCR）",
        fill=(148, 163, 184),
        font=f_sub,
    )

    # Feature pills row
    pills = [
        ("4-Hop WeChat + 3x OCR", (16, 68, 56), (52, 211, 153)),
        ("Fault-Isolated Dual Track", (23, 52, 86), (96, 165, 250)),
        ("First-Run Baseline Guard", (62, 42, 88), (192, 132, 252)),
        ("Zero-Network Quality Gate", (74, 46, 20), (251, 191, 36)),
    ]
    px = 48
    for label, bg, fg in pills:
        tw = draw.textlength(label, font=f_pill)
        pw = int(tw) + 28
        draw.rounded_rectangle([px, 178, px + pw, 210], radius=14, fill=bg, outline=fg, width=1)
        draw.text((px + 14, 185), label, fill=fg, font=f_pill)
        px += pw + 12

    # Left Card: 4-Hop Penetration Pipeline
    lx1, ly1, lx2, ly2 = 48, 232, 626, 592
    draw.rounded_rectangle([lx1, ly1, lx2, ly2], radius=16, fill=(17, 25, 42), outline=(42, 58, 86), width=2)
    draw.text((lx1 + 22, ly1 + 18), "双轨物理故障隔离 + 四级嵌套穿透流水线", fill=(226, 232, 240), font=f_sec)

    hops = [
        ("HOP 1", "官网列表页 / RSS 双轨增量采集", "HtmlListSource + RssSource 物理隔离，单源超时不阻塞", (56, 189, 248)),
        ("HOP 2", "详情页正文清洗 & 外链自动提取", "自动 GBK/UTF-8 解码，精准识别内嵌公众号与图片", (99, 102, 241)),
        ("HOP 3", "公开微信推文穿透 (mp.weixin.qq.com)", "提取 js_content 正文与 mmbiz 长图（纯公开、零绕过）", (16, 185, 129)),
        ("HOP 4", "3x 双三次放大 + 可插拔 OCR + 规则推送", "Tesseract / PaddleOCR 识别纯图榜单 -> 飞书/钉钉/邮件", (245, 158, 11)),
    ]
    hy = ly1 + 60
    for idx, (badge, h_title, h_desc, accent) in enumerate(hops):
        draw.rounded_rectangle([lx1 + 22, hy, lx2 - 22, hy + 64], radius=10, fill=(23, 34, 56), outline=(48, 65, 94), width=1)
        draw.rounded_rectangle([lx1 + 32, hy + 16, lx1 + 104, hy + 46], radius=8, fill=accent)
        draw.text((lx1 + 43, hy + 22), badge, fill=(11, 16, 29), font=f_pill)
        draw.text((lx1 + 118, hy + 10), h_title, fill=(241, 245, 249), font=f_sec)
        draw.text((lx1 + 118, hy + 36), h_desc, fill=(148, 163, 184), font=f_body)
        if idx < len(hops) - 1:
            ax = lx1 + 68
            draw.line([(ax, hy + 64), (ax, hy + 74)], fill=(100, 116, 139), width=2)
        hy += 74

    # Right Card: Terminal Preview & Offline Quality Gate
    rx1, ry1, rx2, ry2 = 650, 232, 1232, 592
    draw.rounded_rectangle([rx1, ry1, rx2, ry2], radius=16, fill=(13, 19, 32), outline=(42, 58, 86), width=2)
    # macOS-style window header
    draw.rounded_rectangle([rx1, ry1, rx2, ry1 + 36], radius=16, fill=(24, 34, 54))
    draw.rectangle([rx1, ry1 + 20, rx2, ry1 + 36], fill=(24, 34, 54))
    for i, col in enumerate([(239, 68, 68), (245, 158, 11), (34, 197, 94)]):
        draw.ellipse([rx1 + 18 + i * 20, ry1 + 12, rx1 + 30 + i * 20, ry1 + 24], fill=col)
    draw.text((rx1 + 88, ry1 + 10), "cn-notice-radar  --  CLI & Offline Quality Gate", fill=(148, 163, 184), font=f_mono)

    term_lines = [
        ("$ cn-notice-radar check --once -c radar.yaml", (125, 211, 252), f_mono_b),
        ("[OK] edu-board: fetched=12 new=1 wechat=1 ocr=1 matched=1", (52, 211, 153), f_mono),
        ("[RADAR MATCH] [Grad Admission] Summer Camp Notice", (251, 191, 36), f_mono_b),
        ("  WeChat  : https://mp.weixin.qq.com/s/demo-camp-2026", (203, 213, 225), f_mono),
        ("  OCR Hit : 3x Bicubic -> Roster Table Keyword Matched", (203, 213, 225), f_mono),
        ("  Notify  : Feishu Webhook + SMTP (X-Radar-Auto: true)", (167, 243, 208), f_mono),
        ("", (0, 0, 0), f_mono),
        ("$ pytest -q  # Zero-Network Behavioral Quality Gate", (125, 211, 252), f_mono_b),
        ("  [PASS] First-run baseline silence (0 alert flood)", (52, 211, 153), f_mono),
        ("  [PASS] 4-hop HTML -> Detail -> WeChat -> 3x OCR", (52, 211, 153), f_mono),
        ("  [PASS] Bidirectional fault isolation & circuit breaker", (52, 211, 153), f_mono),
        ("  [PASS] Idempotency guard & SMTP X-Radar-Auto MIME", (52, 211, 153), f_mono),
        ("8 passed  (100% offline, URL whitelist + secret redaction)", (74, 222, 128), f_mono_b),
    ]
    ty = ry1 + 50
    for text, color, font in term_lines:
        if text:
            draw.text((rx1 + 20, ty), text, fill=color, font=font)
        ty += 23

    # Footer bar
    draw.text(
        (48, 606),
        "Python 3.10+  |  SQLite Idempotency  |  Feishu / DingTalk / WeCom / SMTP  |  github.com/lyrics0097/cn-notice-radar",
        fill=(100, 116, 139),
        font=f_mono,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Save strictly as 24-bit RGB with zero PNG text/EXIF chunks
    img.convert("RGB").save(output_path, format="PNG", optimize=True)


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parent.parent
    out = repo_root / "assets" / "social_preview.png"
    generate_social_preview(out)
    print(f"Generated clean 24-bit 0-metadata banner: {out}")
