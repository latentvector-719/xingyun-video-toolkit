#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""16:9 预告片封面与海报排版合成工具（竖排渐变主标题 + 定向压暗遮罩 + 基线对齐排期 + 2x2 平台网格 + 径向暗底 Logo）。

沉淀自单曲先导预告封面与全片预告海报的合成管线，提供：
- 底图等比裁切（Cover-Fill）、黑场重置与 S 曲线对比度校正、定向高斯压暗遮罩（Readability Scrim）
- 可选局部中值差分检测 + Telea 修复（Median-Diff Inpainting），用于清理角落残留角标
- 竖排纵向渐变主标题、磨砂圆角标签牌、像素级底边基线对齐的日期组合与 2x2 对齐平台网格
- 带径向暗底衬托（Radial Backing）与柔和投影的透明 Logo 叠加

用法：
  # 1. 无外部底图直接生成程序化舞台光效封面示例（支持 starlight_blue / rose_warm 两套主题）
  .venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --theme starlight_blue -o /tmp/cover_demo.png

  # 2. 使用真实底图、透明 Logo 与自定义 JSON 文案合成
  .venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --init-config my_cover.json
  .venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --config my_cover.json --bg-image stage.jpg --logo logo.png -o cover.png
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

from lib import FONT_BOLD, FONT_FLOW, FONT_KAI, FONT_REG, FONT_SERIF_LIGHT, pick_system_font

W, H = 1920, 1080
TITLE_FONT_PATH = pick_system_font(["STXINGKA.TTF", "JasonHandwriting2.ttf"], FONT_KAI)
SERIF_EN_B = pick_system_font(["CALISTB.TTF", "constanb.ttf", "DejaVuSerif-Bold.ttf"], FONT_BOLD)

DEFAULT_CONFIG: dict[str, Any] = {
    "title_vertical": "星海序曲",
    "eyebrow_vertical": "原创特别企划应援单曲",
    "badge_text": "先 行 预 告",
    "english_sub": "STARLIGHT  OVERTURE",
    "studio_name": "星雲小工坊 出品",
    "studio_sub": "非官方粉丝创作企划",
    "release_date_num": "12.22",
    "release_date_label": "零点  同步上线",
    "release_project": "2026 特别企划先导预告",
    "platforms_grid": ["平台 A", "平台 B", "平台 C", "平台 D"],
}


def _procedural_concert_backdrop(theme: str) -> np.ndarray:
    """无外部底图时生成 16:9 舞台灯海程序化底图（BGR uint8）。"""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W * 0.5) / (W * 0.5)
    ny = (yy - H * 0.5) / (H * 0.5)

    if theme == "starlight_blue":
        c_deep = np.array([34.0, 18.0, 10.0], np.float32)    # BGR deep navy
        c_beam = np.array([235.0, 165.0, 88.0], np.float32)  # BGR cyan-blue spotlight
        c_glow = np.array([210.0, 128.0, 148.0], np.float32)
    else:
        c_deep = np.array([26.0, 14.0, 32.0], np.float32)    # BGR deep plum
        c_beam = np.array([156.0, 118.0, 232.0], np.float32) # BGR warm rose
        c_glow = np.array([128.0, 178.0, 245.0], np.float32)

    beam1 = np.exp(-((nx - 0.08) * 1.9 + ny * 0.35) ** 2 * 3.8) * np.clip(1.0 - ny * 0.45, 0.2, 1.0)
    beam2 = np.exp(-((nx - 0.28) * 2.3 - ny * 0.28) ** 2 * 4.5) * np.clip(1.0 - ny * 0.35, 0.2, 1.0)
    floor = np.exp(-((ny - 0.55) / 0.36) ** 2) * np.exp(-((nx - 0.12) / 0.55) ** 2)

    img = c_deep[None, None, :] + c_beam[None, None, :] * (0.48 * beam1 + 0.34 * beam2)[..., None] + c_glow[None, None, :] * (0.38 * floor)[..., None]

    # 程序化观众席灯海散点
    rng = np.random.default_rng(2026)
    dots = np.zeros((H // 2, W // 2, 3), dtype=np.float32)
    for _ in range(180):
        px = int(rng.uniform(0.18, 0.96) * (W // 2))
        py = int(rng.uniform(0.45, 0.88) * (H // 2))
        rr = int(rng.choice([1, 2, 2, 3]))
        amp = float(rng.uniform(0.35, 0.95))
        cv2.circle(dots, (px, py), rr, (c_beam * amp).tolist(), -1, cv2.LINE_AA)
    dots = cv2.GaussianBlur(dots, (0, 0), 2.2)
    img += cv2.resize(dots, (W, H), interpolation=cv2.INTER_LINEAR) * 0.55
    return np.clip(img, 0, 255).astype(np.uint8)


def _prepare_backdrop(bg_image: str | None, theme: str, clean_corner_wm: bool = False) -> np.ndarray:
    """加载或生成 16:9 底图，执行黑场 S 曲线校正、可选角落修复及文字安全区定向压暗。"""
    if bg_image and os.path.isfile(bg_image):
        im = cv2.imdecode(np.fromfile(bg_image, np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            raise RuntimeError(f"Failed to read background image: {bg_image}")
        sh, sw = im.shape[:2]
        if clean_corner_wm:
            # 局部中值滤波差分检测角落亮水印并执行 Telea 修复
            wy1 = int(round(sh * 0.145))
            wx0 = int(round(sw * 0.815))
            roi = im[0:wy1, wx0:sw]
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype(np.float32)
            bg_est = cv2.cvtColor(cv2.medianBlur(roi, 31), cv2.COLOR_BGR2GRAY).astype(np.float32)
            mask = ((gray - bg_est) > 5.0).astype(np.uint8) * 255
            mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=1)
            im[0:wy1, wx0:sw] = cv2.inpaint(roi, mask, 5, cv2.INPAINT_TELEA)

        scale = max(W / float(sw), H / float(sh)) * 1.06
        nw, nh = int(round(sw * scale)), int(round(sh * scale))
        resized = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
        x0 = (nw - W) // 2
        y0 = int(round((nh - H) * 0.45))
        img = resized[y0 : y0 + H, x0 : x0 + W]
    else:
        img = _procedural_concert_backdrop(theme)

    # 黑场重置 + S 曲线对比度校正
    f = img.astype(np.float32) / 255.0
    f = np.clip((f - 0.04) / 0.96, 0.0, 1.0)
    f = f * f * (3.0 - 2.0 * f) * 0.42 + f * 0.58

    # 文字安全区定向高斯压暗遮罩（Readability Scrim）：左侧主标题列 + 右上角厂牌区 + 底部排期带
    gy, gx = np.mgrid[0:H, 0:W].astype(np.float32)
    left_scrim = np.exp(-((gx - 220.0) / 310.0) ** 2) * (1.0 / (1.0 + np.exp((gy - 820.0) / 70.0))) * 0.48
    tr_scrim = np.exp(-((np.maximum(0.0, (W - 240.0) - gx)) / 320.0) ** 2 - (np.maximum(0.0, gy - 120.0) / 130.0) ** 2) * 0.45
    bot_scrim = np.clip((gy - 830.0) / 250.0, 0.0, 1.0) ** 1.35 * 0.64
    f *= ((1.0 - left_scrim) * (1.0 - tr_scrim) * (1.0 - bot_scrim))[..., None]
    return np.clip(f * 255.0, 0, 255).astype(np.uint8)


def _radial_backing(size: tuple[int, int], cx: float, cy: float, radius: float, peak_alpha: int = 95) -> Image.Image:
    """在透明 Logo 背后叠加柔和径向暗底衬托，提升复杂星空/舞台背景下的边缘对比度。"""
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sigma = max(1.0, radius * 0.5)
    alpha = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2.0 * sigma * sigma)) * float(peak_alpha)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = (4, 8, 20)
    rgba[..., 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def _shadowed(base: Image.Image, painter, blur: int = 10, alpha: int = 215) -> None:
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    painter(sh, (8, 4, 18, alpha), True)
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    painter(base, None, False)


def _text_h(layer: Image.Image, text: str, x: float, y: float, size: int, fill, font_path: str, track: float = 0.0, anchor: str = "l", stroke: int = 0) -> float:
    d = ImageDraw.Draw(layer)
    font = ImageFont.truetype(font_path, size)
    ws = [d.textlength(c, font=font) for c in text]
    tw = sum(ws) + track * max(0, len(text) - 1)
    if anchor == "r":
        x -= tw
    elif anchor == "c":
        x -= tw / 2.0
    for c, w_ch in zip(text, ws):
        d.text((x, y), c, font=font, fill=fill, anchor="lm", stroke_width=stroke, stroke_fill=fill)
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
    arr = np.array(layer).astype(np.float32)
    yy = np.clip((np.arange(H, dtype=np.float32) - y0) / max(1.0, float(y1 - y0)), 0.0, 1.0)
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

    backing = _radial_backing(canvas.size, cx, cy, 0.68 * max(target_w, target_h), peak_alpha=90)
    canvas.alpha_composite(backing)

    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    a = logo.split()[3].point(lambda v: int(v * 0.72))
    sh.paste((6, 2, 12, 255), (cx - target_w // 2, cy - target_h // 2 + 3), a)
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    canvas.alpha_composite(logo, (cx - target_w // 2, cy - target_h // 2))
    return target_w


def render_cover(
    cfg: dict[str, Any],
    out_png: str,
    out_jpg: str = "",
    *,
    bg_image: str = "",
    logo_path: str = "",
    theme: str = "starlight_blue",
    clean_corner_wm: bool = False,
) -> None:
    bg = _prepare_backdrop(bg_image or None, theme=theme, clean_corner_wm=clean_corner_wm)
    canvas = Image.fromarray(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    WHITE = (255, 252, 250, 255)
    if theme == "starlight_blue":
        PEARL = (232, 244, 255, 255)
        ACCENT_HI = (176, 224, 255, 255)
        ACCENT_LINE = (138, 198, 255, 245)
        GLOW_COL = (96, 164, 255, 185)
        GRAD_STOPS = [
            (0.00, (255, 255, 255)),
            (0.35, (232, 244, 255)),
            (0.65, (182, 220, 255)),
            (1.00, (146, 174, 255)),
        ]
        BADGE_FILL = (8, 18, 44, 215)
        BADGE_OUTLINE = (158, 216, 255, 240)
    else:
        PEARL = (255, 232, 240, 248)
        ACCENT_HI = (255, 224, 184, 255)
        ACCENT_LINE = (255, 168, 204, 245)
        GLOW_COL = (255, 130, 188, 175)
        GRAD_STOPS = [
            (0.00, (255, 240, 204)),
            (0.40, (255, 248, 236)),
            (0.75, (255, 194, 220)),
            (1.00, (246, 146, 198)),
        ]
        BADGE_FILL = (38, 12, 28, 215)
        BADGE_OUTLINE = (255, 196, 218, 240)

    # 1. 左侧竖排渐变主标题
    title_str = str(cfg["title_vertical"])
    n_chars = max(1, len(title_str))
    t_size = 166 if n_chars <= 3 else 136
    t_cx, t_y0 = 218, 86
    t_gap = -4

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _text_v(glow, title_str, t_cx, t_y0, t_size, GLOW_COL, TITLE_FONT_PATH, gap=t_gap)
    ov.alpha_composite(glow.filter(ImageFilter.GaussianBlur(26)))

    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _text_v(sh, title_str, t_cx, t_y0 + 6, t_size, (4, 8, 22, 235), TITLE_FONT_PATH, gap=t_gap, stroke=6)
    ov.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))

    fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _text_v(fg, title_str, t_cx, t_y0, t_size, WHITE, TITLE_FONT_PATH, gap=t_gap)
    fg = _apply_vertical_gradient(fg, y0=t_y0 + 16, y1=t_y0 + t_size * n_chars - 16, stops=GRAD_STOPS)
    ov.alpha_composite(fg)

    # 2. 右侧竖排眉标与装饰竖线
    def _eyebrow(layer, fill, is_sh):
        _text_v(layer, str(cfg["eyebrow_vertical"]), 368, 114 + (2 if is_sh else 0), 26, fill or PEARL, FONT_SERIF_LIGHT, gap=8, stroke=2 if is_sh else 0)

    _shadowed(ov, _eyebrow, blur=6, alpha=230)
    d = ImageDraw.Draw(ov)
    d.line([(368, 86), (368, 102)], fill=ACCENT_LINE, width=2)
    d.line([(368, 490), (368, 570)], fill=(ACCENT_LINE[0], ACCENT_LINE[1], ACCENT_LINE[2], 165), width=1)

    # 3. 磨砂圆角标签牌 + 英文副标
    bx0, by0, bx1, by1 = 104, 668, 412, 738
    pl_glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(pl_glow).rounded_rectangle([bx0 - 2, by0 - 2, bx1 + 2, by1 + 2], radius=10, fill=(GLOW_COL[0], GLOW_COL[1], GLOW_COL[2], 125))
    ov.alpha_composite(pl_glow.filter(ImageFilter.GaussianBlur(14)))

    pl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pl)
    pd.rounded_rectangle([bx0, by0, bx1, by1], radius=10, fill=BADGE_FILL, outline=BADGE_OUTLINE, width=2)
    pd.rounded_rectangle([bx0 + 12, by0 + 14, bx0 + 19, by1 - 14], radius=3, fill=ACCENT_HI)
    ov.alpha_composite(pl)

    def _badge(layer, fill, is_sh):
        o = 2 if is_sh else 0
        _text_h(layer, str(cfg["badge_text"]), (bx0 + bx1) // 2 + 6, (by0 + by1) // 2 + o, 44, fill or WHITE, FONT_BOLD, track=6, anchor="c", stroke=4 if is_sh else 0)
        _text_h(layer, str(cfg["english_sub"]), bx0 + 4, by1 + 28 + o, 22, fill or ACCENT_HI, SERIF_EN_B, track=4, stroke=3 if is_sh else 0)

    _shadowed(ov, _badge, blur=9, alpha=245)

    # 4. 右上角出品署名（可选叠加透明 Logo）
    right_anchor = W - 104
    if logo_path and os.path.isfile(logo_path):
        lw = _paste_logo(ov, logo_path, W - 144, 128, 144)
        right_anchor = W - 144 - lw // 2 - 26

    def _studio(layer, fill, is_sh):
        o = 2 if is_sh else 0
        _text_h(layer, str(cfg["studio_name"]), right_anchor, 102 + o, 34, fill or WHITE, FONT_BOLD, track=4, anchor="r", stroke=3 if is_sh else 0)
        _text_h(layer, str(cfg["studio_sub"]), right_anchor, 150 + o, 22, fill or PEARL, FONT_REG, track=2, anchor="r", stroke=2 if is_sh else 0)

    _shadowed(ov, _studio, blur=7, alpha=230)

    # 5. 左下角像素级底边基线对齐排期组合
    num_str = str(cfg["release_date_num"])
    rel_str = str(cfg["release_date_label"])
    sub_str = str(cfg["release_project"])
    num_sz, rel_sz, sub_sz, base_y, sub_y = 104, 46, 26, 956, 1012
    f_num = ImageFont.truetype(SERIF_EN_B, num_sz)
    f_rel = ImageFont.truetype(FONT_BOLD, rel_sz)
    f_sub = ImageFont.truetype(FONT_BOLD, sub_sz)
    b_num = f_num.getbbox(num_str, anchor="lm")
    b_rel = f_rel.getbbox(rel_str, anchor="lm")
    b_sub = f_sub.getbbox(sub_str, anchor="lm")
    y_num = base_y - b_num[3]
    y_rel = base_y - b_rel[3]
    x_num = 104 - b_num[0]
    x_sub = 104 - b_sub[0]
    md = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    num_w = sum(md.textlength(c, font=f_num) for c in num_str) + 2 * max(0, len(num_str) - 1)
    x_rel = x_num + num_w + 26

    def _release(layer, fill, is_sh):
        o = 2 if is_sh else 0
        _text_h(layer, num_str, x_num, y_num + o, num_sz, fill or ACCENT_HI, SERIF_EN_B, track=2, stroke=6 if is_sh else 0)
        _text_h(layer, rel_str, x_rel, y_rel + o, rel_sz, fill or WHITE, FONT_BOLD, track=4, stroke=5 if is_sh else 0)
        _text_h(layer, sub_str, x_sub, sub_y + o, sub_sz, fill or PEARL, FONT_BOLD, track=3, stroke=4 if is_sh else 0)

    _shadowed(ov, _release, blur=10, alpha=245)

    # 6. 右下角 2x2 精确对齐平台网格（右边界与中点 '·' 严格垂直对齐）
    plats = list(cfg.get("platforms_grid") or [])
    if len(plats) >= 4:
        p_font = ImageFont.truetype(FONT_BOLD, 28)
        col_w = max(sum(md.textlength(c, font=p_font) for c in p) + 3 * max(0, len(p) - 1) for p in plats[:4])
        right_edge = W - 104
        dot_cx = right_edge - col_w - 22
        col1_right = dot_cx - 22

        def _track_for(text: str) -> float:
            if len(text) <= 1:
                return 0.0
            raw_w = sum(md.textlength(c, font=p_font) for c in text)
            return max(0.0, (col_w - raw_w) / float(len(text) - 1))

        def _platforms(layer, fill, is_sh):
            o = 2 if is_sh else 0
            st = 3 if is_sh else 0
            c_txt = fill or WHITE
            _text_h(layer, plats[0], col1_right, 950 + o, 28, c_txt, FONT_BOLD, track=_track_for(plats[0]), anchor="r", stroke=st)
            _text_h(layer, "·", dot_cx, 950 + o, 28, c_txt, FONT_BOLD, track=0, anchor="c", stroke=st)
            _text_h(layer, plats[1], right_edge, 950 + o, 28, c_txt, FONT_BOLD, track=_track_for(plats[1]), anchor="r", stroke=st)
            _text_h(layer, plats[2], col1_right, 994 + o, 28, c_txt, FONT_BOLD, track=_track_for(plats[2]), anchor="r", stroke=st)
            _text_h(layer, "·", dot_cx, 994 + o, 28, c_txt, FONT_BOLD, track=0, anchor="c", stroke=st)
            _text_h(layer, plats[3], right_edge, 994 + o, 28, c_txt, FONT_BOLD, track=_track_for(plats[3]), anchor="r", stroke=st)

        _shadowed(ov, _platforms, blur=8, alpha=235)
        ImageDraw.Draw(ov).line([(right_edge - 2, 914), (right_edge - 150, 914)], fill=ACCENT_LINE, width=2)

    canvas.alpha_composite(ov)
    rgb = canvas.convert("RGB")
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    rgb.save(out_png)
    if out_jpg:
        os.makedirs(os.path.dirname(os.path.abspath(out_jpg)), exist_ok=True)
        rgb.save(out_jpg, quality=94, subsampling=0)
    print(f"Saved cover: {out_png}" + (f" & {out_jpg}" if out_jpg else ""))


def main() -> None:
    ap = argparse.ArgumentParser(description="16:9 预告片封面与海报排版合成工具")
    ap.add_argument("--init-config", default="", help="导出默认 JSON 配置模板并退出")
    ap.add_argument("--config", default="", help="自定义 JSON 配置文件路径")
    ap.add_argument("--bg-image", default="", help="可选底图路径（不传则生成程序化舞台光效底图）")
    ap.add_argument("--logo", default="", help="可选透明 PNG Logo 路径（叠加于右上角）")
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

    render_cover(
        cfg,
        args.output,
        out_jpg=args.out_jpg,
        bg_image=args.bg_image,
        logo_path=args.logo,
        theme=args.theme,
        clean_corner_wm=args.clean_corner_wm,
    )


if __name__ == "__main__":
    main()
