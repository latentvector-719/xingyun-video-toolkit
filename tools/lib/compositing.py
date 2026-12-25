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


def cam_focus(
    zoom: float,
    focus_x: float,
    focus_y: float,
    pivot_x: float,
    pivot_y: float,
    extra_dx: float = 0.0,
    extra_dy: float = 0.0,
) -> tuple[float, float, float]:
    """2.5D 虚拟镜头特写对焦解算（Macro Close-up -> Pull-back Reveal）。

    当 zoom > 1.0 时平滑锚定至焦点 (focus_x, focus_y)，当 zoom 回到 1.0 时自动零跳变归中至 (pivot_x, pivot_y)。
    """
    cam_dx = -(focus_x - pivot_x) * (zoom - 1.0) + extra_dx
    cam_dy = -(focus_y - pivot_y) * (zoom - 1.0) + extra_dy
    return zoom, cam_dx, cam_dy


def cam_project(
    cx: float,
    cy: float,
    cam_zoom: float,
    cam_dx: float,
    cam_dy: float,
    pivot_x: float,
    pivot_y: float,
    *,
    depth: float = 1.0,
) -> tuple[float, float, float]:
    """将虚拟坐标按镜头中心与视差深度 depth 投影，返回 (out_x, out_y, elem_zoom)。"""
    ez = 1.0 + (cam_zoom - 1.0) * depth
    ox = pivot_x + (cx - pivot_x) * ez + cam_dx * depth
    oy = pivot_y + (cy - pivot_y) * ez + cam_dy * depth
    return ox, oy, ez


def cam_blit(
    frame: np.ndarray,
    spr: Sprite,
    cx: float,
    cy: float,
    cam_zoom: float,
    cam_dx: float,
    cam_dy: float,
    pivot_x: float,
    pivot_y: float,
    *,
    opacity: float = 1.0,
    scale: float = 1.0,
    depth: float = 1.0,
    extra_scale: float = 1.0,
) -> None:
    """结合 2.5D 虚拟镜头缩放与视差深度叠绘 Sprite。"""
    if opacity <= 0.003:
        return
    ox, oy, ez = cam_project(cx, cy, cam_zoom, cam_dx, cam_dy, pivot_x, pivot_y, depth=depth)
    tot_s = ez * extra_scale
    s_spr = spr if abs(tot_s - 1.0) < 0.003 else scale_sprite(spr, tot_s)
    blit_sprite(frame, s_spr, ox, oy, opacity=opacity, scale=scale)


def apply_camera_bg(
    bg: np.ndarray,
    cam_zoom: float,
    cam_dx: float,
    cam_dy: float,
    scale: float,
    *,
    parallax: float = 0.40,
) -> np.ndarray:
    """对底图施加柔和视差缩放与平移（自动钳制平移余量防止漏黑边）。"""
    h, w = bg.shape[:2]
    z = 1.0 + max(0.0, (cam_zoom - 1.0) * parallax) + 0.025
    tx = cam_dx * scale * parallax
    ty = cam_dy * scale * parallax
    max_tx = (z - 1.0) * w * 0.48
    max_ty = (z - 1.0) * h * 0.48
    tx = float(np.clip(tx, -max_tx, max_tx))
    ty = float(np.clip(ty, -max_ty, max_ty))
    M = np.array(
        [
            [z, 0.0, (1.0 - z) * w * 0.5 + tx],
            [0.0, z, (1.0 - z) * h * 0.5 + ty],
        ],
        dtype=np.float32,
    )
    return cv2.warpAffine(bg, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def warp_sprite_3d_y(spr: Sprite, angle_rad: float, perspective: float = 0.0014) -> Sprite:
    """对卡片 Sprite 施加预乘 Alpha 绕 Y 轴真 3D 透视翻转与余弦光影衰减。"""
    rgb, a = spr
    h, w = a.shape[:2]
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    if abs(c) < 0.015:
        return np.zeros((h, 2, 3), dtype=np.float32), np.zeros((h, 2, 1), dtype=np.float32)

    hw, hh = w * 0.5, h * 0.5
    src_pts = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float32)
    dst_pts = []
    for x, y in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
        x3 = x * c
        z3 = x * s
        f = 1.0 / (1.0 + z3 * perspective)
        dst_pts.append([hw + x3 * f, hh + y * f])
    M = cv2.getPerspectiveTransform(src_pts, np.array(dst_pts, dtype=np.float32))
    pm = rgb * a
    w_pm = cv2.warpPerspective(pm, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    w_a = cv2.warpPerspective(a[..., 0], M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
    w_a = np.clip(w_a, 0.0, 1.0)[..., None]
    nrgb = w_pm / np.maximum(w_a, 1e-4)
    shade = 0.80 + 0.20 * abs(c)
    return (nrgb * shade).astype(np.float32), w_a.astype(np.float32)


def rotate_sprite_rgba(spr: Sprite, angle_deg: float) -> Sprite:
    """预乘 Alpha 任意角度平滑旋转 Sprite（适用于黑胶唱盘与扇形展卡，无黑边锯齿）。"""
    if abs(angle_deg) < 0.05:
        return spr
    rgb, a = spr
    h, w = a.shape[:2]
    M = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), angle_deg, 1.0)
    pm = rgb * a
    w_pm = cv2.warpAffine(pm, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    w_a = cv2.warpAffine(a[..., 0], M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
    w_a = np.clip(w_a, 0.0, 1.0)[..., None]
    nrgb = w_pm / np.maximum(w_a, 1e-4)
    return nrgb.astype(np.float32), w_a.astype(np.float32)


def apply_diagonal_sheen_roi(
    frame: np.ndarray,
    cx: float,
    cy: float,
    bw: float,
    bh: float,
    progress: float,
    scale: float,
    *,
    color: tuple[int, int, int] = (250, 235, 198),
    intensity: float = 0.26,
    band_width_frac: float = 0.22,
) -> None:
    """在目标矩形局部 ROI 内叠加斜向烫金高光扫光（4K 零全帧内存开销）。"""
    if progress <= -0.25 or progress >= 1.25 or intensity <= 0.005:
        return
    H, W = frame.shape[:2]
    x0 = max(0, int(round((cx - bw * 0.5) * scale)))
    y0 = max(0, int(round((cy - bh * 0.5) * scale)))
    x1 = min(W, int(round((cx + bw * 0.5) * scale)))
    y1 = min(H, int(round((cy + bh * 0.5) * scale)))
    if x1 <= x0 or y1 <= y0:
        return
    rw, rh = x1 - x0, y1 - y0
    xs = np.linspace(0.0, 1.0, rw, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, rh, dtype=np.float32)[:, None]
    diag = xs * 0.78 + ys * 0.22
    dist = (diag - progress) / max(0.04, band_width_frac)
    band = np.exp(-(dist * dist) * 3.5) * float(intensity)
    ex = np.minimum(xs, 1.0 - xs) * 14.0
    ey = np.minimum(ys, 1.0 - ys) * 14.0
    edge = np.clip(np.minimum(ex, ey), 0.0, 1.0)
    band = (band * edge)[..., None]
    col = np.array(color, dtype=np.float32)[None, None, :]
    frame[y0:y1, x0:x1] = np.clip(frame[y0:y1, x0:x1] + col * band, 0.0, 255.0)


def laplacian_pyramid_blend(
    bg: np.ndarray,
    fg: np.ndarray,
    mask: np.ndarray,
    levels: int = 6,
) -> np.ndarray:
    """Burt-Adelson 多层拉普拉斯金字塔多频段无痕融合（返回与输入同尺寸的 float32 数组）。

    低频层实现大跨度光影与色温平滑过渡（消除硬拼缝/折痕），高频层保留前景纹理（云层、发丝、羽绒）清晰锐度。
    """
    h, w = bg.shape[:2]
    lv_max = max(1, int(levels))
    mult = 1 << lv_max
    pad_h = (mult - (h % mult)) % mult
    pad_w = (mult - (w % mult)) % mult
    m2d = mask[..., 0] if mask.ndim == 3 else mask
    if pad_h > 0 or pad_w > 0:
        bg_p = cv2.copyMakeBorder(bg, 0, pad_h, 0, pad_w, cv2.BORDER_REPLICATE)
        fg_p = cv2.copyMakeBorder(fg, 0, pad_h, 0, pad_w, cv2.BORDER_REPLICATE)
        m_p = cv2.copyMakeBorder(m2d, 0, pad_h, 0, pad_w, cv2.BORDER_REPLICATE)
    else:
        bg_p, fg_p, m_p = bg, fg, m2d

    g_bg = [bg_p.astype(np.float32)]
    g_fg = [fg_p.astype(np.float32)]
    g_m = [np.clip(m_p.astype(np.float32), 0.0, 1.0)]
    for _ in range(lv_max):
        g_bg.append(cv2.pyrDown(g_bg[-1]))
        g_fg.append(cv2.pyrDown(g_fg[-1]))
        g_m.append(cv2.pyrDown(g_m[-1]))

    cur = g_bg[lv_max] * (1.0 - g_m[lv_max][..., None]) + g_fg[lv_max] * g_m[lv_max][..., None]
    for lv in range(lv_max - 1, -1, -1):
        sz = (g_bg[lv].shape[1], g_bg[lv].shape[0])
        lap_bg = g_bg[lv] - cv2.pyrUp(g_bg[lv + 1], dstsize=sz)
        lap_fg = g_fg[lv] - cv2.pyrUp(g_fg[lv + 1], dstsize=sz)
        w_lv = g_m[lv][..., None]
        cur = cv2.pyrUp(cur, dstsize=sz) + lap_bg * (1.0 - w_lv) + lap_fg * w_lv

    return cur[:h, :w, :]
