#!/usr/bin/env python3
"""Generate a clean 1280x640 24-bit RGB, 0-metadata GitHub Social Preview banner.

Swiss International Typographic / Industrial Specification aesthetic.
Pure programmatic Pillow rendering (2x supersampled, zero external assets, zero metadata).
"""

from __future__ import annotations

import os
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


# ---------------------------------------------------------------------------
# Color Palette — Warm Archival Paper + Carbon Ink + Single Vermilion Accent
# ---------------------------------------------------------------------------
BG_PAPER = (247, 246, 242)      # #F7F6F2 warm archival off-white
INK_PRIMARY = (18, 19, 21)      # #121315 deep charcoal printing ink
INK_SECONDARY = (82, 88, 98)    # #525862 restrained technical slate
INK_MUTED = (104, 110, 120)     # #686E78 quiet legible metadata gray
RULE_LINE = (212, 209, 201)     # #D4D1C9 1px Swiss grid hairline
ARROW_LINE = (142, 139, 132)    # #8E8B84 hairline flow connector
ACCENT_RED = (201, 59, 43)      # #C93B2B Swiss vermilion (sole accent)


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_dirs = [
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
        Path("/usr/share/fonts/truetype"),
        Path("/usr/share/fonts/opentype"),
        Path("/usr/share/fonts"),
        Path("/System/Library/Fonts"),
    ]
    for name in candidates:
        p = Path(name)
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
        for d in font_dirs:
            if not d.exists():
                continue
            cand = d / name
            if cand.exists():
                return ImageFont.truetype(str(cand), size=size)
    return ImageFont.load_default()


def _measure_tracked(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    tracking: float = 0.0,
) -> float:
    if not text:
        return 0.0
    total = 0.0
    for idx, ch in enumerate(text):
        total += draw.textlength(ch, font=font)
        if idx < len(text) - 1:
            total += tracking
    return total


def _draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int],
    tracking: float = 0.0,
    align_right: bool = False,
) -> float:
    x, y = xy
    width = _measure_tracked(draw, text, font, tracking=tracking)
    if align_right:
        x -= width
    cursor = x
    for idx, ch in enumerate(text):
        draw.text((cursor, y), ch, fill=fill, font=font)
        cursor += draw.textlength(ch, font=font)
        if idx < len(text) - 1:
            cursor += tracking
    return width


def _draw_flow_arrow(
    draw: ImageDraw.ImageDraw,
    x1: float,
    x2: float,
    y: float,
    color: tuple[int, int, int],
    scale: int,
) -> None:
    """Draw a crisp engineering hairline horizontal arrow from x1 to x2."""
    stroke = max(1, round(1.35 * scale))
    head_len = 7.0 * scale
    head_half_h = 4.0 * scale
    # Shaft stops slightly before tip for crisp apex
    draw.line([(x1, y), (x2 - stroke * 0.5, y)], fill=color, width=stroke)
    # Open chevron arrowhead
    draw.line([(x2 - head_len, y - head_half_h), (x2, y)], fill=color, width=stroke, joint="curve")
    draw.line([(x2 - head_len, y + head_half_h), (x2, y)], fill=color, width=stroke, joint="curve")


def _verify_clean_png(path: Path, expected_size: tuple[int, int]) -> None:
    """Verify exact dimensions, 24-bit RGB mode, and strictly zero PNG metadata chunks."""
    with Image.open(path) as im:
        assert im.size == expected_size, f"Unexpected size: {im.size}"
        assert im.mode == "RGB", f"Unexpected mode: {im.mode}"
        assert im.info == {}, f"Unexpected PNG metadata: {im.info}"

    raw = path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", "Invalid PNG signature"
    pos = 8
    chunks: list[str] = []
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8].decode("ascii")
        chunks.append(ctype)
        pos += 12 + length
    allowed = {"IHDR", "IDAT", "IEND"}
    extra = [c for c in chunks if c not in allowed]
    assert not extra, f"Disallowed PNG chunks found: {extra}"


def generate_social_preview(output_path: Path) -> None:
    W, H = 1280, 640
    S = 2  # 2x supersampling for print-grade typography and crisp vectors
    MX = 80  # Left/Right page margin (1x)
    CW = W - 2 * MX  # 1120px active Swiss grid width

    hi = Image.new("RGB", (W * S, H * S), BG_PAPER)
    draw = ImageDraw.Draw(hi)

    # Typography stack (Noto Sans SC + Arial Bold Neo-Grotesque + Consolas)
    f_meta = _load_font(["consola.ttf", "DejaVuSansMono.ttf"], 14 * S)
    f_num = _load_font(["consolab.ttf", "consola.ttf", "DejaVuSansMono-Bold.ttf"], 16 * S)
    f_hero = _load_font(
        ["arialbd.ttf", "Noto Sans SC Bold (TrueType).otf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"],
        90 * S,
    )
    f_subtitle = _load_font(
        ["Noto Sans SC Medium (TrueType).otf", "msyh.ttc", "Deng.ttf", "DejaVuSans.ttf"],
        27 * S,
    )
    f_step_title = _load_font(
        ["Noto Sans SC Bold (TrueType).otf", "msyhbd.ttc", "Dengb.ttf", "DejaVuSans-Bold.ttf"],
        23 * S,
    )
    f_step_desc = _load_font(
        ["Noto Sans SC (TrueType).otf", "msyh.ttc", "Deng.ttf", "DejaVuSans.ttf"],
        16 * S,
    )
    f_footer = _load_font(["consola.ttf", "DejaVuSansMono.ttf"], 14 * S)

    # -----------------------------------------------------------------------
    # 1. Top Metadata Header Bar (y = 54..96)
    # -----------------------------------------------------------------------
    meta_y = 59 * S
    # Small crisp vermilion Swiss square registration mark
    meta_bbox = draw.textbbox((0, 0), "LYRICS0097", font=f_meta)
    meta_mid_y = meta_y + (meta_bbox[1] + meta_bbox[3]) / 2.0
    sq_half = 3.5 * S
    draw.rectangle(
        [
            MX * S,
            meta_mid_y - sq_half,
            MX * S + sq_half * 2,
            meta_mid_y + sq_half,
        ],
        fill=ACCENT_RED,
    )

    _draw_tracked_text(
        draw,
        ((MX + 16) * S, meta_y),
        "LYRICS0097 / CN-NOTICE-RADAR",
        font=f_meta,
        fill=INK_SECONDARY,
        tracking=1.25 * S,
    )
    _draw_tracked_text(
        draw,
        ((W - MX) * S, meta_y),
        "MIT · PYTHON 3.10+",
        font=f_meta,
        fill=INK_MUTED,
        tracking=1.2 * S,
        align_right=True,
    )

    # -----------------------------------------------------------------------
    # 2. Hero Typography Zone — Generous Negative Space (y = 144..320)
    # -----------------------------------------------------------------------
    # Optical left alignment compensation (-3px) for curved 'c' glyph
    _draw_tracked_text(
        draw,
        ((MX - 3) * S, 144 * S),
        "cn-notice-radar",
        font=f_hero,
        fill=INK_PRIMARY,
        tracking=-2.5 * S,
    )

    _draw_tracked_text(
        draw,
        (MX * S, 262 * S),
        "中文生态双轨公告穿透雷达",
        font=f_subtitle,
        fill=INK_SECONDARY,
        tracking=1.4 * S,
    )

    # -----------------------------------------------------------------------
    # 3. Bottom 4-Stage Engineering Pipeline — Pure 1px Hairline Swiss Grid
    # -----------------------------------------------------------------------
    steps = [
        ("01", "官网 / RSS", "双轨隔离采集"),
        ("02", "详情页解析", "GBK / UTF-8 清洗"),
        ("03", "公众号穿透", "公开推文与长图"),
        ("04", "3× 放大 OCR", "飞书 / 钉钉 / 邮件"),
    ]

    col_w = CW // 4  # 280px per column
    num_y = 402 * S
    title_y = 440 * S
    desc_y = 480 * S

    # Vertical optical midpoint of index numbers for exact arrow alignment
    num_bbox = draw.textbbox((0, 0), "01", font=f_num)
    arrow_y = num_y + (num_bbox[1] + num_bbox[3]) / 2.0

    for idx, (num, title, desc) in enumerate(steps):
        col_x = MX + idx * col_w

        # Index number in sole vermilion accent
        num_w = _draw_tracked_text(
            draw,
            (col_x * S, num_y),
            num,
            font=f_num,
            fill=ACCENT_RED,
            tracking=0.8 * S,
        )

        # Horizontal hairline arrow connecting stage i -> i+1
        if idx < len(steps) - 1:
            arrow_x1 = col_x * S + num_w + 16 * S
            arrow_x2 = (MX + (idx + 1) * col_w - 22) * S
            _draw_flow_arrow(draw, arrow_x1, arrow_x2, arrow_y, ARROW_LINE, scale=S)

        # Stage title (line 1)
        draw.text((col_x * S, title_y), title, fill=INK_PRIMARY, font=f_step_title)

        # Stage concise descriptor (line 2)
        draw.text((col_x * S, desc_y), desc, fill=INK_SECONDARY, font=f_step_desc)

    # -----------------------------------------------------------------------
    # 4. Quiet Monospace Specification Footer (y = 556..600)
    # -----------------------------------------------------------------------
    footer_y = 576 * S
    _draw_tracked_text(
        draw,
        (MX * S, footer_y),
        "Fault-Isolated · Baseline Silence · Offline Quality Gate",
        font=f_footer,
        fill=INK_MUTED,
        tracking=0.3 * S,
    )
    _draw_tracked_text(
        draw,
        ((W - MX) * S, footer_y),
        "github.com/lyrics0097/cn-notice-radar",
        font=f_footer,
        fill=INK_MUTED,
        tracking=0.3 * S,
        align_right=True,
    )

    # Downsample 2x -> 1x with Lanczos for crisp anti-aliased print quality
    img = hi.resize((W, H), Image.Resampling.LANCZOS)

    # Draw razor-sharp 1px structural hairlines natively at 1x (zero blur/aliasing)
    draw_1x = ImageDraw.Draw(img)
    # Top header hairline
    draw_1x.line([(MX, 96), (W - MX, 96)], fill=RULE_LINE, width=1)
    # Pipeline top grid hairline + 4 subtle 5px downward Swiss tick marks
    draw_1x.line([(MX, 368), (W - MX, 368)], fill=RULE_LINE, width=1)
    for idx in range(4):
        tx = MX + idx * col_w
        draw_1x.line([(tx, 368), (tx, 374)], fill=RULE_LINE, width=1)
    # Bottom specification footer hairline
    draw_1x.line([(MX, 556), (W - MX, 556)], fill=RULE_LINE, width=1)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Strictly 24-bit RGB PNG with zero metadata chunks (only IHDR/IDAT/IEND)
    img.convert("RGB").save(output_path, format="PNG", optimize=True)
    _verify_clean_png(output_path, (W, H))


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parent.parent
    out = repo_root / "assets" / "social_preview.png"
    generate_social_preview(out)
    print(f"Generated clean 24-bit 0-metadata banner: {out}")
