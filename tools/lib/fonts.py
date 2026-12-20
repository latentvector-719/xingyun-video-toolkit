# -*- coding: utf-8 -*-
"""通用字体解析、缓存、逐字缺字检查与回退、艺术字/渐变字渲染。"""
from __future__ import annotations

import math
import os
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

_LIB_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.dirname(_LIB_DIR)
BUNDLED_FONT_DIR = os.path.join(_TOOLS_DIR, "fonts")


def _detect_system_font_dirs() -> list[str]:
    candidates = [
        r"C:\Windows\Fonts",
        "/mnt/c/Windows/Fonts",
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/truetype/ubuntu",
        "/usr/share/fonts/opentype/noto",
        "/usr/share/fonts/truetype/noto",
        "/usr/share/fonts",
        "/System/Library/Fonts",
        "/Library/Fonts",
    ]
    return [d for d in candidates if os.path.isdir(d)]


SYSTEM_FONT_DIRS = _detect_system_font_dirs()
FONT_DIR = SYSTEM_FONT_DIRS[0] if SYSTEM_FONT_DIRS else BUNDLED_FONT_DIR
FONT_BRUSH = os.path.join(BUNDLED_FONT_DIR, "MaShanZheng-Regular.ttf")


def pick_font(candidates: Sequence[str], fallback: str = FONT_BRUSH) -> str:
    """按优先级返回第一个存在的字体路径。"""
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return fallback


def pick_system_font(names: Sequence[str], fallback: str = FONT_BRUSH) -> str:
    """按字体文件名跨平台搜索（依次查系统字体目录、项目内置 tools/fonts/）。"""
    search_dirs = [*SYSTEM_FONT_DIRS, BUNDLED_FONT_DIR]
    for name in names:
        if not name:
            continue
        if os.path.isfile(name):
            return name
        for d in search_dirs:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    return fallback


FONT_REG = pick_system_font(
    ["msyh.ttc", "simhei.ttf", "LXGWWenKai-Regular.ttf", "ZCOOLXiaoWei-Regular.ttf", "Yozai-Regular.ttf"],
    FONT_BRUSH,
)
FONT_BOLD = pick_system_font(
    ["msyhbd.ttc", "simhei.ttf", "SmileySans-Oblique.ttf", "ZCOOLQingKeHuangYou-Regular.ttf", "LXGWWenKai-Regular.ttf"],
    FONT_REG,
)
FONT_THIN = pick_system_font(
    ["msyhl.ttc", "SourceHanSerifSC-Light.otf", "ChenYuluoyan-2.0-Thin.ttf", "LXGWWenKai-Regular.ttf"],
    FONT_REG,
)
FONT_FLOW = pick_system_font(
    ["FZSTK.TTF", "STXINGKA.TTF", "Slidexiaxing-Regular.ttf", "Slidechunfeng-Regular.ttf", "MaShanZheng-Regular.ttf"],
    FONT_REG,
)
FONT_KAI = pick_system_font(
    ["STXINGKA.TTF", "JasonHandwriting2.ttf", "LXGWWenKai-Regular.ttf", "MaShanZheng-Regular.ttf"],
    FONT_FLOW,
)
FONT_SYM = pick_system_font(
    ["seguisym.ttf", "DejaVuSans.ttf", "Ubuntu-Regular.ttf"],
    FONT_REG,
)

_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_glyph_cache: dict[tuple[str, str], bool] = {}
_fallback_log: set[str] = set()


def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    """带缓存地加载 TrueType 字体。"""
    k = (path, size)
    if k not in _font_cache:
        _font_cache[k] = ImageFont.truetype(path, size)
    return _font_cache[k]


def has_glyph(path: str, ch: str) -> bool:
    """检测指定字体是否包含某字符字形（排除 .notdef 豆腐块）。"""
    if ch.isspace():
        return True
    k = (path, ch)
    if k in _glyph_cache:
        return _glyph_cache[k]
    f = get_font(path, 64)
    m = f.getmask(ch)
    ok = m.getbbox() is not None
    if ok:
        nd = f.getmask("\uffff")
        if nd.size == m.size and bytes(nd) == bytes(m):
            ok = False
    _glyph_cache[k] = ok
    return ok


def font_for_char(path: str, ch: str, ctx: str = "", fallbacks: Sequence[str] | None = None) -> str:
    """为单个字符选择可用字体，主字体缺字时自动按顺序回退并打印一次性提示。"""
    chain = (path, *(fallbacks if fallbacks is not None else (FONT_KAI, FONT_REG, FONT_SYM)))
    for p in chain:
        if has_glyph(p, ch):
            if p != path:
                msg = f"[glyph-fallback] '{ch}' in 「{ctx}」: {os.path.basename(path)} -> {os.path.basename(p)}"
                if msg not in _fallback_log:
                    _fallback_log.add(msg)
                    if not os.environ.get("XINGYUN_PROGRESS_DIR"):
                        print(msg)
            return p
    print(f"[glyph-MISSING] '{ch}' in 「{ctx}」 not found in any font!")
    return path


def render_text_image(
    runs: Sequence[tuple[str, str, int, tuple[int, int, int, int]]],
    pad: int = 6,
) -> Image.Image:
    """将多段 (text, font_path, size, rgba) 渲染为基线对齐、逐字缺字回退的透明 RGBA 图像。"""
    ctx = "".join(r[0] for r in runs)
    items = []
    for text, path, size, rgba in runs:
        for ch in text:
            items.append((ch, get_font(font_for_char(path, ch, ctx), size), rgba))
    if not items:
        return Image.new("RGBA", (max(1, 2 * pad), max(1, 2 * pad)), (0, 0, 0, 0))
    asc = max(f.getmetrics()[0] for _, f, _ in items)
    desc = max(f.getmetrics()[1] for _, f, _ in items)
    width = int(math.ceil(sum(f.getlength(ch) for ch, f, _ in items)))
    img = Image.new("RGBA", (width + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = float(pad)
    for ch, f, rgba in items:
        d.text((x, pad + asc), ch, font=f, fill=rgba, anchor="ls")
        x += f.getlength(ch)
    return img


def render_gradient_text(
    text: str,
    font_path: str,
    size: int,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    pad: int = 6,
) -> Image.Image:
    """渲染纵向金属/珠光渐变艺术字透明 RGBA 图像。"""
    mask_img = render_text_image([(text, font_path, size, (255, 255, 255, 255))], pad=pad)
    arr = np.asarray(mask_img, np.float32)
    h, w = arr.shape[:2]
    alpha = arr[..., 3]
    ys = np.where(alpha > 20)[0]
    y0, y1 = (int(ys.min()), int(ys.max())) if ys.size else (0, max(1, h - 1))
    t = np.clip((np.arange(h, dtype=np.float32) - y0) / max(1.0, float(y1 - y0)), 0.0, 1.0)[:, None, None]
    c_top = np.array(top_rgb, np.float32)[None, None, :]
    c_bot = np.array(bot_rgb, np.float32)[None, None, :]
    rgb = c_top * (1.0 - t) + c_bot * t
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")
