#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨平台多画幅封面与分集系列海报排版合成工具（16:9 / 4:3 / 3:4 + 拉普拉斯金字塔融合 + 移动端缩略图大字层级）。

沉淀自预告封面与正片多平台（B站 4:3 / 抖音与小红书 3:4 / 横屏 16:9）4K 封面管线，提供：
- 多画幅原生排版：`16:9`（`1920×1080`）、`4:3`（`2880×2160`，兼容 B站 `16:10` 裁切安全带并避让右下时长角标）、
  `3:4`（`2160×2880`，避让抖音左上置顶/左下播放量与小红书右上角标，支持 `01 | 章节名` 移动端缩略图高对比系列排版）
- 底图无痕融合延展：接入 `laplacian_pyramid_blend` 多层拉普拉斯金字塔融合、黑场重置与 S 曲线对比度校正、定向压暗遮罩（Readability Scrim）与角落 Telea 修复
- 竖排/横排纵向渐变书法主标题、深色宝石描边防缩略发糊、像素级基线对齐排期、2×2 对齐平台网格与径向暗底透明 Logo 叠加

用法：
  # 1. 生成 16:9 预告封面 / 4:3 横版正片封面 / 3:4 竖版分集系列封面（无需外部底图直接试跑）
  .venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --aspect 16:9 -o /tmp/cover_16x9.png
  .venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --aspect 4:3 -o /tmp/cover_4x3.png
  .venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --aspect 3:4 --chapter-num 01 --chapter-title 序曲开篇 -o /tmp/cover_3x4_ch1.png

  # 2. 导出 JSON 配置并结合真实底图与透明 Logo 合成
  .venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --init-config my_cover.json
  .venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --config my_cover.json --aspect 3:4 --bg-image portrait.jpg --logo logo.png -o cover.png
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(_THIS_DIR)), "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from lib import (
    BUNDLED_FONT_DIR,
    FONT_BOLD,
    FONT_BRUSH,
    FONT_KAI,
    FONT_REG,
    FONT_SERIF_LIGHT,
    inpaint_bright_strokes,
    laplacian_pyramid_blend,
    pick_font,
    pick_system_font,
    shear_rgba_italic,
)

ASPECT_SIZES: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "4:3": (2880, 2160),
    "3:4": (2160, 2880),
}

TITLE_FONT_PATH = pick_system_font(["STXINGKA.TTF", "JasonHandwriting2.ttf"], FONT_KAI)
BRUSH_FONT_PATH = pick_font([os.path.join(BUNDLED_FONT_DIR, "MaShanZheng-Regular.ttf")], FONT_BRUSH)
SMILEY_FONT_PATH = pick_font([os.path.join(BUNDLED_FONT_DIR, "SmileySans-Oblique.ttf")], FONT_BOLD)
SERIF_EN_B = pick_system_font(["CALISTB.TTF", "constanb.ttf", "DejaVuSerif-Bold.ttf"], FONT_BOLD)

DEFAULT_CONFIG: dict[str, Any] = {
    "title_vertical": "星海序曲",
    "eyebrow_vertical": "原创特别企划应援作品",
    "top_kicker": "2026 特别企划正片",
    "badge_text": "先 行 预 告",
    "english_sub": "STARLIGHT  OVERTURE",
    "hook_quote": "把星光写进歌里，把回响留给远方",
    "three_acts_line": "第一乐章 · 远方来信 · 终章纪实",
    "studio_name": "星雲小工坊 出品",
    "studio_sub": "非官方粉丝创作企划",
    "release_date_num": "12.22",
    "release_date_label": "零点  同步上线",
    "release_project": "2026 特别企划先导预告",
    "platforms_grid": ["平台 A", "平台 B", "平台 C", "平台 D"],
    "chapter_num": "",
    "chapter_title": "",
}


def _procedural_concert_backdrop(w: int, h: int, theme: str) -> np.ndarray:
    """无外部底图时生成追光光锥 + 拉普拉斯金字塔云层融合的程序化舞台底图（BGR uint8）。"""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)

    if theme == "starlight_blue":
        c_deep = np.array([34.0, 18.0, 10.0], np.float32)
        c_beam = np.array([235.0, 165.0, 88.0], np.float32)
        c_cloud = np.array([218.0, 182.0, 148.0], np.float32)
    else:
        c_deep = np.array([26.0, 14.0, 32.0], np.float32)
        c_beam = np.array([156.0, 118.0, 232.0], np.float32)
        c_cloud = np.array([175.0, 168.0, 238.0], np.float32)

    # 物理斜射追光光锥（右上 -> 左下发散）
    beam_axis = 0.28 - 0.22 * ny
    sigma = 0.24 + 0.10 * np.clip(ny + 1.0, 0.0, 2.0)
    cone = np.exp(-0.5 * ((nx - beam_axis) / sigma) ** 2) * np.clip(1.05 - ny * 0.35, 0.2, 1.0)
    sky = c_deep[None, None, :] + c_beam[None, None, :] * (0.62 * cone)[..., None]

    # 底部多尺度体积云浪前景层 + 6 层拉普拉斯金字塔无痕融合
    rng = np.random.default_rng(2026)
    noise_low = cv2.resize(rng.uniform(0.25, 1.0, (12, 16)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    noise_hi = cv2.resize(rng.uniform(0.0, 0.45, (48, 64)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    cloud_tex = np.clip(noise_low * 0.72 + noise_hi * 0.45, 0.0, 1.15)[..., None]
    cloud_fg = c_deep[None, None, :] * 0.8 + c_cloud[None, None, :] * cloud_tex * 0.68
    horizon_wave = 0.48 + 0.06 * np.sin(nx * 3.6) + 0.03 * np.cos(nx * 7.2)
    cloud_mask = np.clip((ny - horizon_wave) / 0.22, 0.0, 1.0)
    blended = laplacian_pyramid_blend(sky, cloud_fg, cloud_mask, levels=5)

    # 观众席/掌心星尘散点
    dots = np.zeros((max(1, h // 3), max(1, w // 3), 3), dtype=np.float32)
    dh, dw = dots.shape[:2]
    for _ in range(150):
        px = int(rng.uniform(0.16, 0.94) * dw)
        py = int(rng.uniform(0.28, 0.86) * dh)
        rr = int(rng.choice([1, 2, 2, 3]))
        amp = float(rng.uniform(0.35, 0.95))
        cv2.circle(dots, (px, py), rr, (c_beam * amp).tolist(), -1, cv2.LINE_AA)
    dots = cv2.GaussianBlur(dots, (0, 0), 2.2)
    blended += cv2.resize(dots, (w, h), interpolation=cv2.INTER_LINEAR) * 0.48
    return np.clip(blended, 0, 255).astype(np.uint8)


def _prepare_backdrop(w: int, h: int, aspect: str, bg_image: str | None, theme: str, clean_corner_wm: bool = False) -> np.ndarray:
    """加载或生成指定画幅底图，执行拉普拉斯金字塔边缘延展、S 曲线对比度校正与安全区定向压暗。"""
    if bg_image and os.path.isfile(bg_image):
        im = cv2.imdecode(np.fromfile(bg_image, np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            raise RuntimeError(f"Failed to read background image: {bg_image}")
        sh, sw = im.shape[:2]
        if clean_corner_wm:
            inpaint_bright_strokes(im, (0, int(round(sh * 0.145)), int(round(sw * 0.815)), sw), diff_thresh=5.0, in_place=True)

        # 若原图比例与目标画幅差异较大（如竖图拓宽为 4:3），采用程序化舞台场 + 拉普拉斯金字塔无接缝融合
        src_ratio = sw / float(max(1, sh))
        dst_ratio = w / float(h)
        if aspect == "4:3" and src_ratio < 0.95:
            stage_bg = _procedural_concert_backdrop(w, h, theme)
            scale = (h * 0.96) / float(sh)
            nw, nh = int(round(sw * scale)), int(round(sh * scale))
            fg_resized = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
            fg_full = stage_bg.copy()
            mask = np.zeros((h, w), dtype=np.float32)
            x0 = max(0, w - nw)
            y0 = h - nh
            cw_fit = min(nw, w - x0)
            fg_full[y0 : y0 + nh, x0 : x0 + cw_fit] = fg_resized[:, :cw_fit]
            ramp = np.clip(np.linspace(0.0, 1.0, max(1, int(cw_fit * 0.22)), dtype=np.float32), 0.0, 1.0)
            mask[y0 : y0 + nh, x0 : x0 + cw_fit] = 1.0
            mask[y0 : y0 + nh, x0 : x0 + len(ramp)] = ramp[None, :]
            img = np.clip(laplacian_pyramid_blend(stage_bg, fg_full, mask, levels=5), 0, 255).astype(np.uint8)
        else:
            scale = max(w / float(sw), h / float(sh)) * 1.04
            nw, nh = int(round(sw * scale)), int(round(sh * scale))
            resized = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
            x0 = (nw - w) // 2
            y0 = int(round((nh - h) * 0.42))
            img = resized[y0 : y0 + h, x0 : x0 + w]
    else:
        img = _procedural_concert_backdrop(w, h, theme)

    f = img.astype(np.float32) / 255.0
    f = np.clip((f - 0.04) / 0.96, 0.0, 1.0)
    f = f * f * (3.0 - 2.0 * f) * 0.42 + f * 0.58

    gy, gx = np.mgrid[0:h, 0:w].astype(np.float32)
    if aspect == "3:4":
        top_scrim = np.clip((h * 0.24 - gy) / (h * 0.24), 0.0, 1.0) ** 1.3 * 0.36
        bot_scrim = np.clip((gy - h * 0.58) / (h * 0.42), 0.0, 1.0) ** 1.25 * 0.68
        f *= ((1.0 - top_scrim) * (1.0 - bot_scrim))[..., None]
    else:
        left_scrim = np.exp(-((gx - w * 0.16) / (w * 0.22)) ** 2) * (1.0 / (1.0 + np.exp((gy - h * 0.78) / (h * 0.07)))) * 0.46
        bot_scrim = np.clip((gy - h * 0.76) / (h * 0.24), 0.0, 1.0) ** 1.35 * 0.60
        f *= ((1.0 - left_scrim) * (1.0 - bot_scrim))[..., None]
    return np.clip(f * 255.0, 0, 255).astype(np.uint8)


def _radial_backing(size: tuple[int, int], cx: float, cy: float, radius: float, peak_alpha: int = 95) -> Image.Image:
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sigma = max(1.0, radius * 0.5)
    alpha = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2.0 * sigma * sigma)) * float(peak_alpha)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = (4, 8, 20)
    rgba[..., 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def _shadowed(base: Image.Image, painter, blur: int = 10, alpha: int = 220) -> None:
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    painter(sh, (6, 10, 24, alpha), True)
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    painter(base, None, False)


def _text_h(layer: Image.Image, text: str, x: float, y: float, size: int, fill, font_path: str, track: float = 0.0, anchor: str = "l", stroke: int = 0, stroke_fill=None) -> float:
    d = ImageDraw.Draw(layer)
    font = ImageFont.truetype(font_path, size)
    ws = [d.textlength(c, font=font) for c in text]
    tw = sum(ws) + track * max(0, len(text) - 1)
    if anchor == "r":
        x -= tw
    elif anchor == "c":
        x -= tw / 2.0
    sf = stroke_fill if stroke_fill is not None else fill
    for c, w_ch in zip(text, ws):
        d.text((x, y), c, font=font, fill=fill, anchor="lm", stroke_width=stroke, stroke_fill=sf)
        x += w_ch + track
    return tw


def _text_v(layer: Image.Image, text: str, cx: int, y0: int, size: int, fill, font_path: str, gap: int = 0, stroke: int = 0) -> int:
    d = ImageDraw.Draw(layer)
    font = ImageFont.truetype(font_path, size)
    y = y0
    for c in text:
        d.text((cx, y), c, font=font, fill=fill, anchor="mt", stroke_width=stroke, stroke_fill=fill)
        y += size + gap
    return y


def _apply_vertical_gradient(layer: Image.Image, y0: int, y1: int, stops: list[tuple[float, tuple[int, int, int]]]) -> Image.Image:
    h = layer.height
    arr = np.array(layer).astype(np.float32)
    yy = np.clip((np.arange(h, dtype=np.float32) - y0) / max(1.0, float(y1 - y0)), 0.0, 1.0)
    pos = np.array([s[0] for s in stops], dtype=np.float32)
    cols = np.array([s[1] for s in stops], dtype=np.float32)
    for c in range(3):
        grad = np.interp(yy, pos, cols[:, c])[:, None]
        arr[:, :, c] *= grad / 255.0
    return Image.fromarray(np.clip(np.round(arr), 0, 255).astype(np.uint8))


def _paste_logo(canvas: Image.Image, logo_path: str, cx: int, cy: int, target_h: int) -> int:
    logo = Image.open(logo_path).convert("RGBA")
    bbox = logo.getbbox()
    if bbox:
        logo = logo.crop(bbox)
    target_w = round(target_h * logo.width / max(1, logo.height))
    logo = logo.resize((target_w, target_h), Image.LANCZOS)
    canvas.alpha_composite(_radial_backing(canvas.size, cx, cy, 0.68 * max(target_w, target_h), peak_alpha=90))
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    a = logo.split()[3].point(lambda v: int(v * 0.72))
    sh.paste((6, 2, 12, 255), (cx - target_w // 2, cy - target_h // 2 + 3), a)
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    canvas.alpha_composite(logo, (cx - target_w // 2, cy - target_h // 2))
    return target_w


def _palette_for(theme: str):
    white = (255, 252, 250, 255)
    gold_stops = [(0.00, (255, 252, 228)), (0.48, (255, 220, 134)), (1.00, (236, 174, 68))]
    if theme == "starlight_blue":
        return dict(
            white=white,
            pearl=(232, 244, 255, 255),
            accent=(176, 224, 255, 255),
            line=(138, 198, 255, 245),
            glow=(96, 164, 255, 185),
            grad=[(0.0, (255, 255, 255)), (0.35, (232, 244, 255)), (0.68, (176, 218, 255)), (1.0, (146, 176, 255))],
            gold_stops=gold_stops,
            badge_fill=(8, 18, 44, 218),
            badge_outline=(158, 216, 255, 240),
            deep_stroke=(6, 16, 40, 245),
        )
    return dict(
        white=white,
        pearl=(255, 232, 240, 248),
        accent=(255, 224, 184, 255),
        line=(255, 168, 204, 245),
        glow=(255, 130, 188, 175),
        grad=[(0.0, (255, 240, 204)), (0.40, (255, 248, 236)), (0.75, (255, 194, 220)), (1.0, (246, 146, 198))],
        gold_stops=gold_stops,
        badge_fill=(38, 12, 28, 218),
        badge_outline=(255, 196, 218, 240),
        deep_stroke=(28, 8, 22, 245),
    )


def _render_layout_16x9(ov: Image.Image, cfg: dict[str, Any], pal: dict, w: int, h: int, logo_path: str) -> None:
    title_str = str(cfg["title_vertical"])
    n_chars = max(1, len(title_str))
    t_size = 166 if n_chars <= 3 else 136
    t_cx, t_y0, t_gap = 218, 86, -4

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    _text_v(glow, title_str, t_cx, t_y0, t_size, pal["glow"], TITLE_FONT_PATH, gap=t_gap)
    ov.alpha_composite(glow.filter(ImageFilter.GaussianBlur(26)))

    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    _text_v(sh, title_str, t_cx, t_y0 + 6, t_size, (4, 8, 22, 235), TITLE_FONT_PATH, gap=t_gap, stroke=6)
    ov.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))

    fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    _text_v(fg, title_str, t_cx, t_y0, t_size, pal["white"], TITLE_FONT_PATH, gap=t_gap)
    fg = _apply_vertical_gradient(fg, y0=t_y0 + 16, y1=t_y0 + t_size * n_chars - 16, stops=pal["grad"])
    ov.alpha_composite(fg)

    _shadowed(ov, lambda lyr, f, s: _text_v(lyr, str(cfg["eyebrow_vertical"]), 368, 114 + (2 if s else 0), 26, f or pal["pearl"], FONT_SERIF_LIGHT, gap=8, stroke=2 if s else 0), blur=6)
    d = ImageDraw.Draw(ov)
    d.line([(368, 86), (368, 102)], fill=pal["line"], width=2)
    d.line([(368, 490), (368, 570)], fill=(pal["line"][0], pal["line"][1], pal["line"][2], 165), width=1)

    bx0, by0, bx1, by1 = 104, 668, 412, 738
    pl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pl)
    pd.rounded_rectangle([bx0, by0, bx1, by1], radius=10, fill=pal["badge_fill"], outline=pal["badge_outline"], width=2)
    pd.rounded_rectangle([bx0 + 12, by0 + 14, bx0 + 19, by1 - 14], radius=3, fill=pal["accent"])
    ov.alpha_composite(pl)

    def _badge(lyr, f, s):
        o = 2 if s else 0
        _text_h(lyr, str(cfg["badge_text"]), (bx0 + bx1) // 2 + 6, (by0 + by1) // 2 + o, 44, f or pal["white"], FONT_BOLD, track=6, anchor="c", stroke=4 if s else 0)
        _text_h(lyr, str(cfg["english_sub"]), bx0 + 4, by1 + 28 + o, 22, f or pal["accent"], SERIF_EN_B, track=4, stroke=3 if s else 0)

    _shadowed(ov, _badge, blur=9)

    right_anchor = w - 104
    if logo_path and os.path.isfile(logo_path):
        lw = _paste_logo(ov, logo_path, w - 144, 128, 144)
        right_anchor = w - 144 - lw // 2 - 26
    _shadowed(
        ov,
        lambda lyr, f, s: (
            _text_h(lyr, str(cfg["studio_name"]), right_anchor, 102 + (2 if s else 0), 34, f or pal["white"], FONT_BOLD, track=4, anchor="r", stroke=3 if s else 0),
            _text_h(lyr, str(cfg["studio_sub"]), right_anchor, 150 + (2 if s else 0), 22, f or pal["pearl"], FONT_REG, track=2, anchor="r", stroke=2 if s else 0),
        ),
        blur=7,
    )

    num_str, rel_str, sub_str = str(cfg["release_date_num"]), str(cfg["release_date_label"]), str(cfg["release_project"])
    num_sz, rel_sz, sub_sz, base_y, sub_y = 104, 46, 26, 956, 1012
    f_num, f_rel, f_sub = ImageFont.truetype(SERIF_EN_B, num_sz), ImageFont.truetype(FONT_BOLD, rel_sz), ImageFont.truetype(FONT_BOLD, sub_sz)
    b_num, b_rel, b_sub = f_num.getbbox(num_str, anchor="lm"), f_rel.getbbox(rel_str, anchor="lm"), f_sub.getbbox(sub_str, anchor="lm")
    y_num, y_rel = base_y - b_num[3], base_y - b_rel[3]
    x_num, x_sub = 104 - b_num[0], 104 - b_sub[0]
    md = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    num_w = sum(md.textlength(c, font=f_num) for c in num_str) + 2 * max(0, len(num_str) - 1)
    x_rel = x_num + num_w + 26
    _shadowed(
        ov,
        lambda lyr, f, s: (
            _text_h(lyr, num_str, x_num, y_num + (2 if s else 0), num_sz, f or pal["accent"], SERIF_EN_B, track=2, stroke=6 if s else 0),
            _text_h(lyr, rel_str, x_rel, y_rel + (2 if s else 0), rel_sz, f or pal["white"], FONT_BOLD, track=4, stroke=5 if s else 0),
            _text_h(lyr, sub_str, x_sub, sub_y + (2 if s else 0), sub_sz, f or pal["pearl"], FONT_BOLD, track=3, stroke=4 if s else 0),
        ),
        blur=10,
    )

    plats = list(cfg.get("platforms_grid") or [])
    if len(plats) >= 4:
        p_font = ImageFont.truetype(FONT_BOLD, 28)
        col_w = max(sum(md.textlength(c, font=p_font) for c in p) + 3 * max(0, len(p) - 1) for p in plats[:4])
        right_edge = w - 104
        dot_cx = right_edge - col_w - 22
        col1_right = dot_cx - 22

        def _tr(t_s: str) -> float:
            return 0.0 if len(t_s) <= 1 else max(0.0, (col_w - sum(md.textlength(c, font=p_font) for c in t_s)) / float(len(t_s) - 1))

        def _plats(lyr, f, s):
            o, st, c_t = (2 if s else 0), (3 if s else 0), (f or pal["white"])
            _text_h(lyr, plats[0], col1_right, 950 + o, 28, c_t, FONT_BOLD, track=_tr(plats[0]), anchor="r", stroke=st)
            _text_h(lyr, "·", dot_cx, 950 + o, 28, c_t, FONT_BOLD, anchor="c", stroke=st)
            _text_h(lyr, plats[1], right_edge, 950 + o, 28, c_t, FONT_BOLD, track=_tr(plats[1]), anchor="r", stroke=st)
            _text_h(lyr, plats[2], col1_right, 994 + o, 28, c_t, FONT_BOLD, track=_tr(plats[2]), anchor="r", stroke=st)
            _text_h(lyr, "·", dot_cx, 994 + o, 28, c_t, FONT_BOLD, anchor="c", stroke=st)
            _text_h(lyr, plats[3], right_edge, 994 + o, 28, c_t, FONT_BOLD, track=_tr(plats[3]), anchor="r", stroke=st)

        _shadowed(ov, _plats, blur=8)
        ImageDraw.Draw(ov).line([(right_edge - 2, 914), (right_edge - 150, 914)], fill=pal["line"], width=2)


def _render_layout_4x3(ov: Image.Image, cfg: dict[str, Any], pal: dict, w: int, h: int, logo_path: str) -> None:
    """4:3 4K 横版布局（2880x2160）：兼容 B站 16:10 裁切安全带（y ∈ [190, 1970]），避让右下时长角标。"""
    cx_left = int(w * 0.31)
    lx = 180
    if logo_path and os.path.isfile(logo_path):
        lw = _paste_logo(ov, logo_path, lx + 82, 260, 160)
        sx = lx + lw + 36
    else:
        sx = lx
    _shadowed(
        ov,
        lambda lyr, f, s: (
            _text_h(lyr, str(cfg["studio_name"]), sx, 232 + (3 if s else 0), 52, f or pal["white"], FONT_BOLD, track=6, stroke=4 if s else 0),
            _text_h(lyr, str(cfg["studio_sub"]), sx, 300 + (3 if s else 0), 34, f or pal["pearl"], FONT_REG, track=4, stroke=3 if s else 0),
        ),
        blur=10,
    )

    _shadowed(ov, lambda lyr, f, s: _text_h(lyr, f"— {cfg['top_kicker']} —", cx_left, 490 + (3 if s else 0), 56, f or pal["pearl"], FONT_SERIF_LIGHT, track=10, anchor="c", stroke=4 if s else 0), blur=10)

    # 斜切大字号书法主标题
    t_str = str(cfg["title_vertical"])
    t_sz = 340 if len(t_str) <= 3 else 270
    t_tmp = Image.new("RGBA", (w, 560), (0, 0, 0, 0))
    _text_h(t_tmp, t_str, cx_left, 280, t_sz, pal["white"], BRUSH_FONT_PATH, track=24, anchor="c")
    t_tmp = shear_rgba_italic(t_tmp, 10.0)
    t_glow = t_tmp.filter(ImageFilter.GaussianBlur(34))
    ov.alpha_composite(t_glow, (0, 560))
    t_fg = _apply_vertical_gradient(t_tmp, 80, 480, pal["grad"])
    ov.alpha_composite(t_fg, (0, 560))

    _shadowed(ov, lambda lyr, f, s: _text_h(lyr, str(cfg["english_sub"]), cx_left, 1090 + (3 if s else 0), 42, f or pal["accent"], SERIF_EN_B, track=14, anchor="c", stroke=3 if s else 0), blur=8)

    # 胶囊副标牌 + 诗意钩子 + 三幕看点（严格位于 16:10 安全带 y <= 1930 内）
    bx0, by0, bx1, by1 = cx_left - 420, 1185, cx_left + 420, 1295
    pl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(pl).rounded_rectangle([bx0, by0, bx1, by1], radius=55, fill=pal["badge_fill"], outline=pal["badge_outline"], width=3)
    ov.alpha_composite(pl)
    _shadowed(ov, lambda lyr, f, s: _text_h(lyr, f"{cfg['badge_text']}  ·  {cfg['release_date_num']}", cx_left, (by0 + by1) // 2 + (2 if s else 0), 48, f or pal["white"], FONT_BOLD, track=8, anchor="c", stroke=4 if s else 0), blur=8)

    _shadowed(ov, lambda lyr, f, s: _text_h(lyr, str(cfg["hook_quote"]), cx_left, 1455 + (3 if s else 0), 68, f or pal["white"], BRUSH_FONT_PATH, track=8, anchor="c", stroke=5 if s else 0), blur=12)
    _shadowed(ov, lambda lyr, f, s: _text_h(lyr, str(cfg["three_acts_line"]), cx_left, 1630 + (3 if s else 0), 40, f or pal["pearl"], FONT_BOLD, track=6, anchor="c", stroke=3 if s else 0), blur=9)
    _shadowed(ov, lambda lyr, f, s: _text_h(lyr, f"2026 . {cfg['release_date_num']}", cx_left, 1795 + (3 if s else 0), 66, f or pal["gold_stops"][1][1] + (255,), SERIF_EN_B, track=10, anchor="c", stroke=5 if s else 0), blur=10)


def _render_layout_3x4(ov: Image.Image, cfg: dict[str, Any], pal: dict, w: int, h: int, logo_path: str) -> None:
    """3:4 4K 竖版布局（2160x2880）：避让抖音左上置顶/左下播放量与小红书右上角标，支持移动端巨字分集系列封面。"""
    ch_num = str(cfg.get("chapter_num") or "").strip()
    ch_ttl = str(cfg.get("chapter_title") or "").strip()

    # 顶部安全区眉标（居中偏右或安全留白，避开左上「置顶」标签 x<360, y<220 与右上播放圆标 x>1880）
    if logo_path and os.path.isfile(logo_path):
        _paste_logo(ov, logo_path, 450, 175, 118)
        _shadowed(ov, lambda lyr, f, s: _text_h(lyr, str(cfg["top_kicker"]), 545, 175 + (2 if s else 0), 58, f or pal["pearl"], FONT_BOLD, track=8, stroke=5 if s else 0), blur=10)
    else:
        _shadowed(ov, lambda lyr, f, s: _text_h(lyr, str(cfg["top_kicker"]), w // 2, 175 + (2 if s else 0), 62, f or pal["pearl"], FONT_BOLD, track=10, anchor="c", stroke=5 if s else 0), blur=10)

    if ch_num and ch_ttl:
        # 移动端 128x171px 缩略图高可读巨字分集系列模式（左上大主标 + 底部鎏金章节号 | 得意黑巨字标题）
        t_str = str(cfg["title_vertical"])
        t_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        _text_h(t_layer, t_str, 138, 470, 290 if len(t_str) <= 3 else 235, pal["white"], BRUSH_FONT_PATH, track=14, stroke=12, stroke_fill=pal["deep_stroke"])
        ov.alpha_composite(_apply_vertical_gradient(t_layer, 310, 630, pal["grad"]))

        # 底部巨字信息带（y ∈ [1960, 2560]，严格避开左下 y>2620 播放量角标区）
        eyebrow = f"{cfg['three_acts_line']}"
        _shadowed(ov, lambda lyr, f, s: _text_h(lyr, eyebrow, w // 2, 1980 + (3 if s else 0), 58, f or pal["pearl"], FONT_BOLD, track=6, anchor="c", stroke=6 if s else 0), blur=12)

        hero = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        num_x = 180
        num_w = _text_h(hero, ch_num, num_x, 2265, 310, (255, 230, 150, 255), SMILEY_FONT_PATH, track=6, stroke=14, stroke_fill=pal["deep_stroke"])
        # 同倾角鎏金分隔斜杠
        sx0 = int(num_x + num_w + 54)
        ImageDraw.Draw(hero).line([(sx0 + 34, 2115), (sx0 - 18, 2415)], fill=(255, 220, 132, 245), width=16)
        hero_gold = _apply_vertical_gradient(hero, 2090, 2430, pal["gold_stops"])
        ov.alpha_composite(hero_gold)

        ttl_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        _text_h(ttl_layer, ch_ttl, sx0 + 84, 2268, 268 if len(ch_ttl) <= 4 else 210, pal["white"], SMILEY_FONT_PATH, track=10, stroke=14, stroke_fill=pal["deep_stroke"])
        ov.alpha_composite(ttl_layer)

        _shadowed(ov, lambda lyr, f, s: _text_h(lyr, str(cfg["hook_quote"]), w // 2, 2545 + (3 if s else 0), 56, f or pal["accent"], FONT_BOLD, track=6, anchor="c", stroke=6 if s else 0), blur=10)
    else:
        # 3:4 竖版总封面模式：左中大号竖排渐变书法主标题 + 底部居中收束胶囊与导语
        t_str = str(cfg["title_vertical"])
        n_c = max(1, len(t_str))
        t_sz = 260 if n_c <= 3 else 210
        t_cx, t_y0 = 330, 390
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        _text_v(glow, t_str, t_cx, t_y0, t_sz, pal["glow"], BRUSH_FONT_PATH, gap=-8)
        ov.alpha_composite(glow.filter(ImageFilter.GaussianBlur(34)))
        fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        _text_v(fg, t_str, t_cx, t_y0, t_sz, pal["white"], BRUSH_FONT_PATH, gap=-8)
        ov.alpha_composite(_apply_vertical_gradient(fg, t_y0, t_y0 + t_sz * n_c, pal["grad"]))

        _shadowed(ov, lambda lyr, f, s: _text_v(lyr, str(cfg["eyebrow_vertical"]), 560, 430 + (3 if s else 0), 46, f or pal["pearl"], FONT_SERIF_LIGHT, gap=14, stroke=3 if s else 0), blur=8)

        bx0, by0, bx1, by1 = w // 2 - 480, 2140, w // 2 + 480, 2248
        pl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(pl).rounded_rectangle([bx0, by0, bx1, by1], radius=54, fill=pal["badge_fill"], outline=pal["badge_outline"], width=3)
        ov.alpha_composite(pl)
        _shadowed(ov, lambda lyr, f, s: _text_h(lyr, f"2026 . {cfg['release_date_num']}  ·  {cfg['badge_text']}", w // 2, (by0 + by1) // 2 + (2 if s else 0), 48, f or pal["white"], FONT_BOLD, track=8, anchor="c", stroke=4 if s else 0), blur=8)
        _shadowed(ov, lambda lyr, f, s: _text_h(lyr, str(cfg["hook_quote"]), w // 2, 2395 + (3 if s else 0), 76, f or pal["white"], BRUSH_FONT_PATH, track=8, anchor="c", stroke=6 if s else 0), blur=12)
        _shadowed(ov, lambda lyr, f, s: _text_h(lyr, str(cfg["three_acts_line"]), w // 2, 2535 + (3 if s else 0), 42, f or pal["pearl"], FONT_BOLD, track=6, anchor="c", stroke=4 if s else 0), blur=9)


def render_cover(
    cfg: dict[str, Any],
    out_png: str,
    out_jpg: str = "",
    *,
    aspect: str = "16:9",
    bg_image: str = "",
    logo_path: str = "",
    theme: str = "starlight_blue",
    clean_corner_wm: bool = False,
) -> None:
    w, h = ASPECT_SIZES.get(aspect, ASPECT_SIZES["16:9"])
    bg = _prepare_backdrop(w, h, aspect, bg_image or None, theme=theme, clean_corner_wm=clean_corner_wm)
    canvas = Image.fromarray(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB)).convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pal = _palette_for(theme)

    if aspect == "4:3":
        _render_layout_4x3(ov, cfg, pal, w, h, logo_path)
    elif aspect == "3:4":
        _render_layout_3x4(ov, cfg, pal, w, h, logo_path)
    else:
        _render_layout_16x9(ov, cfg, pal, w, h, logo_path)

    canvas.alpha_composite(ov)
    rgb = canvas.convert("RGB")
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    rgb.save(out_png)
    if out_jpg:
        os.makedirs(os.path.dirname(os.path.abspath(out_jpg)), exist_ok=True)
        rgb.save(out_jpg, quality=94, subsampling=0)
    print(f"Saved cover ({aspect}, {w}x{h}): {out_png}" + (f" & {out_jpg}" if out_jpg else ""))


def main() -> None:
    ap = argparse.ArgumentParser(description="跨平台多画幅（16:9 / 4:3 / 3:4）封面与分集系列海报排版合成工具")
    ap.add_argument("--init-config", default="", help="导出默认 JSON 配置模板并退出")
    ap.add_argument("--config", default="", help="自定义 JSON 配置文件路径")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "4:3", "3:4"], help="目标画幅比例（16:9 预告 / 4:3 横版 / 3:4 竖版）")
    ap.add_argument("--chapter-num", default="", help="3:4 移动端巨字分集编号（如 '01'、'02'、'END'）")
    ap.add_argument("--chapter-title", default="", help="3:4 移动端巨字分集四字标题（如 '序曲开篇'、'终章谢幕'）")
    ap.add_argument("--bg-image", default="", help="可选底图路径（不传则生成追光+拉普拉斯金字塔云层程序化底图）")
    ap.add_argument("--logo", default="", help="可选透明 PNG Logo 路径")
    ap.add_argument("--theme", default="starlight_blue", choices=["starlight_blue", "rose_warm"])
    ap.add_argument("--clean-corner-wm", action="store_true", help="对底图右上角执行局部中值差分 + Telea 修复")
    ap.add_argument("-o", "--output", default="poster_cover_composer.png", help="输出 PNG 路径")
    ap.add_argument("--out-jpg", default="", help="可选同步输出 JPG 路径")
    args = ap.parse_args()

    if args.init_config:
        with open(args.init_config, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        print(f"Wrote config template -> {args.init_config}")
        return

    cfg = dict(DEFAULT_CONFIG)
    if args.config and os.path.isfile(args.config):
        with open(args.config, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    if args.chapter_num:
        cfg["chapter_num"] = args.chapter_num
    if args.chapter_title:
        cfg["chapter_title"] = args.chapter_title

    render_cover(
        cfg,
        args.output,
        out_jpg=args.out_jpg,
        aspect=args.aspect,
        bg_image=args.bg_image,
        logo_path=args.logo,
        theme=args.theme,
        clean_corner_wm=args.clean_corner_wm,
    )


if __name__ == "__main__":
    main()
