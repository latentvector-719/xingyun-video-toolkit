# -*- coding: utf-8 -*-
"""通用视频合成、缓动函数、Sprite 发光/缩放/叠绘、Logo 紧致裁切与星尘粒子绘制。"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image, ImageDraw

Sprite = tuple[np.ndarray, np.ndarray]  # (rgb float32 HxWx3 [0..255], alpha float32 HxWx1 [0..1])


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def ease_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1.0 - (1.0 - x) ** 3


def ease_in_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2


def seg_progress(t: float, a: float, b: float) -> float:
    """将时间 t 线性归一化到 [a, b] -> [0.0, 1.0]。"""
    return float(min(max((t - a) / (b - a), 0.0), 1.0))


def to_sprite(img: Image.Image) -> Sprite:
    a = np.asarray(img.convert("RGBA"), np.float32)
    return a[..., :3].copy(), a[..., 3:4] / 255.0


def tight_crop_rgba(img: Image.Image, alpha_threshold: int = 8) -> Image.Image:
    """自动裁去透明 PNG 四周多余透明留白。"""
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba)
    ys, xs = np.where(arr[..., 3] > alpha_threshold)
    if ys.size == 0:
        return rgba
    return rgba.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


def load_logo_sprite(
    logo_path: str,
    diameter: int,
    *,
    glow_rgb: tuple[int, int, int] = (255, 195, 225),
    glow_radius: float = 16.0,
    glow_strength: float = 0.55,
) -> Sprite:
    """加载透明 Logo，紧致裁切后按原图比例缩放（以目标高度 diameter 为准，防止拉伸变形）并叠加柔和外发光。"""
    img = tight_crop_rgba(Image.open(logo_path))
    if img.height > 0:
        nh = int(round(diameter))
        nw = max(1, int(round(diameter * img.width / img.height)))
    else:
        nw = nh = int(round(diameter))
    img = img.resize((nw, nh), Image.Resampling.LANCZOS)
    return glow_sprite(img, glow_rgb, glow_radius, glow_strength, shadow=False)


def glow_sprite(
    img: Image.Image,
    glow_rgb: tuple[int, int, int],
    radius: float,
    strength: float,
    shadow: bool = True,
    *,
    shadow_radius: float = 3.0,
    shadow_strength: float = 0.55,
) -> Sprite:
    """为透明 RGBA 图像添加彩色外发光与可选柔和暗底投影。"""
    pad = int(max(radius, shadow_radius) * 3) + 8
    big = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    big.alpha_composite(img, (pad, pad))
    rgb, a = to_sprite(big)
    al = a[..., 0]
    out_rgb = np.zeros_like(rgb)
    out_a = np.zeros_like(al)
    if shadow:
        sh = cv2.GaussianBlur(al, (0, 0), shadow_radius)
        sh = np.clip(np.roll(sh, 2, axis=0) * shadow_strength, 0.0, 0.92)
        out_a = sh
    if strength > 0:
        g = cv2.GaussianBlur(al, (0, 0), radius) * strength
        g = np.clip(g, 0, 0.92)
        na = g + out_a * (1 - g)
        out_rgb = (
            np.array(glow_rgb, np.float32) * g[..., None] + out_rgb * (out_a * (1 - g))[..., None]
        ) / np.maximum(na, 1e-4)[..., None]
        out_a = na
    fa = al
    na = fa + out_a * (1 - fa)
    out_rgb = (
        rgb * fa[..., None] + out_rgb * (out_a * (1 - fa))[..., None]
    ) / np.maximum(na, 1e-4)[..., None]
    return out_rgb.astype(np.float32), na[..., None].astype(np.float32)


def scale_sprite(spr: Sprite, s: float) -> Sprite:
    """预乘 alpha 缩放 Sprite，避免透明边缘发黑或重影。"""
    if abs(s - 1.0) < 1e-3:
        return spr
    rgb, a = spr
    h, w = a.shape[:2]
    nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    interp = cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR
    pm = cv2.resize(rgb * a, (nw, nh), interpolation=interp)
    na = cv2.resize(a[..., 0], (nw, nh), interpolation=interp)[..., None]
    nrgb = pm / np.maximum(na, 1e-4)
    return nrgb.astype(np.float32), na.astype(np.float32)


def blit_sprite(
    frame: np.ndarray,
    spr: Sprite,
    cx: float,
    cy: float,
    opacity: float = 1.0,
    mask_fn=None,
    scale: float = 1.0,
) -> None:
    """将 Sprite 居中叠加到 float32 RGB 帧缓冲上（支持虚拟坐标系 scale 缩放，自动裁剪越界区域）。"""
    if opacity <= 0.003:
        return
    H, W = frame.shape[:2]
    rgb, a = spr
    h, w = a.shape[:2]
    x0 = int(round(cx * scale - w / 2))
    y0 = int(round(cy * scale - h / 2))
    fx0, fy0 = max(0, x0), max(0, y0)
    fx1, fy1 = min(W, x0 + w), min(H, y0 + h)
    if fx1 <= fx0 or fy1 <= fy0:
        return
    sx0, sy0 = fx0 - x0, fy0 - y0
    sa = a[sy0 : sy0 + (fy1 - fy0), sx0 : sx0 + (fx1 - fx0)] * opacity
    if mask_fn is not None:
        rows = np.arange(fy0, fy1, dtype=np.float32) / scale
        sa = sa * mask_fn(rows)[:, None, None]
    sc = rgb[sy0 : sy0 + (fy1 - fy0), sx0 : sx0 + (fx1 - fx0)]
    dst = frame[fy0:fy1, fx0:fx1]
    dst += (sc - dst) * sa


def add_glow_points(
    frame: np.ndarray,
    xs,
    ys,
    inten,
    color: tuple[int, int, int],
    glow_sigma: float = 6.0,
    core: float = 1.0,
    glow: float = 1.0,
    scale: float = 1.0,
) -> None:
    """向量化绘制带高亮核心与 1/4 分辨率光晕的星尘/粒子点（支持虚拟坐标系 scale 缩放）。"""
    H, W = frame.shape[:2]
    xs = np.asarray(xs, np.float32) * scale
    ys = np.asarray(ys, np.float32) * scale
    inten = np.asarray(inten, np.float32)
    if xs.size == 0:
        return
    inb = (xs >= 0) & (xs < W) & (ys >= 0) & (ys < H)
    xs, ys, inten = xs[inb], ys[inb], inten[inb]
    if xs.size == 0:
        return
    col = np.array(color, np.float32)
    if core > 0:
        xi = xs.astype(np.int32)
        yi = ys.astype(np.int32)
        buf = np.zeros((H, W), np.float32)
        np.add.at(buf, (yi, xi), inten)
        buf = cv2.GaussianBlur(buf, (0, 0), max(0.6, 1.1 * scale)) * 6.0 * core
        frame += np.clip(buf, 0, 1.6)[..., None] * col
    if glow > 0:
        q = 4 if scale >= 0.8 else 2
        xq = np.clip((xs / q).astype(np.int32), 0, W // q - 1)
        yq = np.clip((ys / q).astype(np.int32), 0, H // q - 1)
        g = np.zeros((H // q, W // q), np.float32)
        np.add.at(g, (yq, xq), inten)
        gs = max(0.6, glow_sigma * scale / q)
        g = cv2.GaussianBlur(g, (0, 0), gs) * (gs ** 2) * 2.2 * glow
        g = cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR)
        frame += np.clip(g, 0, 1.2)[..., None] * col


def blur_sprite(spr: Sprite, sigma: float) -> Sprite:
    """预乘 Alpha 高斯模糊（光学拉焦 Rack Focus），避免透明边缘发黑。"""
    if sigma < 0.25:
        return spr
    rgb, a = spr
    pm = cv2.GaussianBlur(rgb * a, (0, 0), sigma)
    na = cv2.GaussianBlur(a[..., 0], (0, 0), sigma)[..., None]
    nrgb = pm / np.maximum(na, 1e-4)
    return nrgb.astype(np.float32), na.astype(np.float32)


def blit_sprite_uint8(
    frame_u8: np.ndarray,
    spr: Sprite,
    cx: float,
    cy: float,
    opacity: float = 1.0,
    scale: float = 1.0,
    bgr: bool = True,
) -> None:
    """将 Sprite 原地 ROI 混叠到 uint8 帧缓冲上（零全帧 float32 拷贝，适用于 4K60fps 源视频字幕叠加）。"""
    if opacity <= 0.003:
        return
    H, W = frame_u8.shape[:2]
    rgb, a = spr
    h, w = a.shape[:2]
    x0 = int(round(cx * scale - w / 2.0))
    y0 = int(round(cy * scale - h / 2.0))
    fx0, fy0 = max(0, x0), max(0, y0)
    fx1, fy1 = min(W, x0 + w), min(H, y0 + h)
    if fx1 <= fx0 or fy1 <= fy0:
        return
    sx0, sy0 = fx0 - x0, fy0 - y0
    sa = a[sy0 : sy0 + (fy1 - fy0), sx0 : sx0 + (fx1 - fx0)] * float(opacity)
    sc = rgb[sy0 : sy0 + (fy1 - fy0), sx0 : sx0 + (fx1 - fx0)]
    if bgr:
        sc = sc[..., ::-1]
    roi = frame_u8[fy0:fy1, fx0:fx1].astype(np.float32)
    roi += (sc - roi) * sa
    frame_u8[fy0:fy1, fx0:fx1] = np.clip(roi, 0.0, 255.0).astype(np.uint8)


def chromatic_aberration(frame: np.ndarray, shift_px: int = 3) -> np.ndarray:
    """水平 RGB/BGR 通道分离色差（Chromatic Aberration）。"""
    if shift_px <= 0:
        return frame
    out = frame.copy()
    out[:, shift_px:, 2] = frame[:, :-shift_px, 2]
    out[:, :-shift_px, 0] = frame[:, shift_px:, 0]
    return out


def camera_shake(frame: np.ndarray, dx: float, dy: float) -> np.ndarray:
    """亚像素级镜头微震位移（边界像素复制填充，避免黑边）。"""
    if abs(dx) < 0.1 and abs(dy) < 0.1:
        return frame
    h, w = frame.shape[:2]
    mat = np.array([[1.0, 0.0, float(dx)], [0.0, 1.0, float(dy)]], dtype=np.float32)
    return cv2.warpAffine(frame, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def draw_four_point_star(size: int, fill_rgba: tuple[int, int, int, int]) -> Image.Image:
    """生成四角星芒 RGBA 图像（用于标题装饰线锚点与画框高光）。"""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = (size - 1) / 2.0
    r_out = size * 0.46
    r_in = size * 0.11
    pts = []
    for i in range(8):
        ang = i * math.pi / 4.0 - math.pi / 2.0
        r = r_out if i % 2 == 0 else r_in
        pts.append((c + math.cos(ang) * r, c + math.sin(ang) * r))
    d.polygon(pts, fill=fill_rgba)
    return img
