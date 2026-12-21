#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""时间轴纵列涟漪唤醒与零点击飞行中 2D -> 3D 星海长廊穿梭模板（横竖双画幅 16:9 & 9:16，通用脱敏版）。

核心技术特征（总长 10.4s，2 段共享单条跨段连续 C² 轨道，零外部素材直接运行）：
  1. seg1 (0.0–3.8s)：飞蝶沿左侧时间轴纵列自上而下依次点出一列 6 朵金色涟漪（配 6 阶上行钢片琴泛音），
     每朵涟漪绽开 +0.10s 后紧接着向右浮现 1 位创作者名牌；
  2. seg2 (3.8–10.4s)：零点击、零倒纸切屏——飞蝶从列表底部回旋飞向画面纵深途中，
     6 张 2D 名牌原位像素级对齐（< 0.01px）自然分离并内倾 64° 升维为走廊两侧的 3D 鎏金立牌（带金属侧棱与黑曜石镜面倒影），
     无缝接通后方 8 座新艺术鎏金画碑与 5 重流金星盘拱门，最终破光落版至精确贴合文本宽度的搜索框光标。

用法：
  .venv/bin/python showcases/2026-12-21-interactive-atelier-promo/ripple_cascade_to_3d_corridor.py --draft --workers 2 -o /tmp/corridor_16x9.mp4
  .venv/bin/python showcases/2026-12-21-interactive-atelier-promo/ripple_cascade_to_3d_corridor.py --aspect 9:16 --draft --workers 2 -o /tmp/corridor_9x16.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(_THIS_DIR)), "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from lib import (  # noqa: E402
    ButterflyWingRig,
    ContinuousSplineTrack,
    FONT_SERIF_LIGHT,
    FONT_SYM,
    FONT_WENKAI,
    HoverOscillation,
    IncrementalRenderer,
    SegmentProgress,
    SegmentSpec,
    SplineKeyframe,
    Sprite,
    add_glow_points,
    add_incremental_args,
    apply_camera_bg,
    apply_diagonal_sheen_roi,
    blit_sprite,
    build_render_profile,
    cam_blit,
    cam_project,
    close_video_writer,
    draw_touch_ripple_roi,
    ease_out,
    glow_sprite,
    make_vignette,
    normalize_peak,
    open_video_writer,
    parse_segments_arg,
    render_gradient_text,
    render_text_image,
    seg_progress,
    smoothstep,
    synth_celesta_bell,
    synth_corridor_flythrough,
    to_sprite,
    write_wav_stereo,
)

COL_INK_DARK = (59, 50, 38)
COL_INK_MID = (92, 70, 50)
COL_INK_MUTED = (126, 106, 82)
COL_GOLD_ANTIQUE = (176, 141, 87)
COL_GOLD_RICH = (201, 162, 39)
COL_GOLD_LIGHT = (242, 209, 139)
COL_GOLD_PALE = (250, 235, 198)
FONT_FALLBACKS = (FONT_WENKAI, FONT_SERIF_LIGHT, FONT_SYM)

SEG_BOUNDS = {"seg1_cascade": (0.0, 3.80), "seg2_corridor_outro": (3.80, 10.40)}
T_OUTRO = 7.90
TOTAL_DUR = 10.40

DEFAULT_CONFIG: dict[str, Any] = {
    "roster_title": "星尘创作者 · 开放共创",
    "roster_sub": "因热爱相聚的线上创意小队 · 期待同行的你",
    "invite_text": "✦  在线加入共创计划  ·  一起把灵感写进光影  ✦",
    "members": [
        {"name": "Atelier.星辰", "role": "企划统筹 · 交互架构"},
        {"name": "Atelier.弦歌", "role": "原创配乐 · 混音母带"},
        {"name": "Atelier.浮光", "role": "视觉分镜 · 动态设计"},
        {"name": "Atelier.云帆", "role": "插画绘制 · 票根装帧"},
        {"name": "Atelier.拾光", "role": "内容策展 · 巡航归档"},
        {"name": "Atelier.凌霄", "role": "渲染引擎 · 空间特效"},
    ],
    "brand_name": "Starlight Atelier",
    "domain_url": "atelier-demo.example",
    "search_prefix": "浏览器直接搜索  ",
    "cta_label": "✦  开启你的线上星海漫游  ✦",
}


def _sc(v: float, scale: float) -> int:
    return max(1, int(round(v * scale)))


def _layout(aspect: str) -> tuple[int, int, float, float]:
    return (1920, 1080, 960.0, 540.0) if aspect == "16:9" else (1080, 1920, 540.0, 940.0)


def _make_parchment(w: int, h: int, seed: int = 501) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / max(1, w - 1) - 0.5) * 2.0
    ny = (yy / max(1, h - 1) - 0.5) * 2.0
    t = (np.clip(np.sqrt(nx * nx * 0.85 + ny * ny * 0.95) / 1.25, 0.0, 1.0) ** 1.35)[..., None]
    bg = np.array([250.0, 245.0, 236.0], np.float32) * (1.0 - t) + np.array([237.0, 224.0, 200.0], np.float32) * t
    rng = np.random.default_rng(seed)
    bg += rng.normal(0.0, 1.2, size=(h, w, 1)).astype(np.float32)
    return np.clip(bg * make_vignette(w, h, strength=0.07, power=2.0), 0.0, 255.0).astype(np.float32)


def _node_times(n_rows: int) -> list[float]:
    return [0.32 + idx * 0.32 for idx in range(n_rows)]


def _roster_metrics(aspect: str, scx: float) -> tuple[float, float, float, float, float, float]:
    if aspect == "16:9":
        return 98.0, 154.0, 258.0, 96.0, scx - 445.0 + 22.0, 912.0
    return 280.0, 342.0, 485.0, 132.0, scx - 365.0 + 22.0, 1420.0


def _build_member_rows(members: list[dict[str, str]], aspect: str, scale: float) -> list[Sprite]:
    rows: list[Sprite] = []
    rw = _sc(890.0 if aspect == "16:9" else 730.0, scale)
    rh = _sc(72.0 if aspect == "16:9" else 88.0, scale)
    for m in members:
        im = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        nx, ny = _sc(22.0, scale), rh // 2
        d.ellipse((nx - _sc(9, scale), ny - _sc(9, scale), nx + _sc(9, scale), ny + _sc(9, scale)), fill=(*COL_GOLD_RICH, 255), outline=(252, 247, 237, 255), width=max(1, _sc(2.5, scale)))
        cx0 = _sc(54.0, scale)
        d.rounded_rectangle((cx0, _sc(4, scale), rw - 2, rh - _sc(4, scale)), radius=_sc(12, scale), fill=(252, 247, 237, 240), outline=(*COL_GOLD_ANTIQUE, 135), width=1)
        sn = render_text_image([(m["name"], FONT_SERIF_LIGHT, _sc(27 if aspect == "16:9" else 26, scale), (*COL_INK_DARK, 255))], pad=1, fallbacks=FONT_FALLBACKS)
        sr = render_text_image([(m["role"], FONT_WENKAI, _sc(23 if aspect == "16:9" else 22, scale), (*COL_INK_MID, 230))], pad=1, fallbacks=FONT_FALLBACKS)
        if aspect == "16:9":
            im.alpha_composite(sn, (cx0 + _sc(24, scale), (rh - sn.height) // 2))
            im.alpha_composite(sr, (cx0 + _sc(260, scale), (rh - sr.height) // 2))
        else:
            im.alpha_composite(sn, (cx0 + _sc(20, scale), _sc(10, scale)))
            im.alpha_composite(sr, (cx0 + _sc(20, scale), _sc(46, scale)))
        rows.append(to_sprite(im))
    return rows


def _build_shared_track(aspect: str, n_rows: int) -> ContinuousSplineTrack:
    vw, vh, scx, _scy = _layout(aspect)
    tns = _node_times(n_rows)
    _hty, _hsy, y_start, y_step, tl_x, _inv_y = _roster_metrics(aspect, scx)
    t_canyon = SEG_BOUNDS["seg2_corridor_outro"][0]
    y_logo = 235.0 if aspect == "16:9" else 510.0

    kfs = [
        SplineKeyframe(0.0, -160.0, y_start - 45.0, 128.0, rest_heading=96.0, flap_hz=3.3),
        SplineKeyframe(tns[0], tl_x, y_start, 118.0, rest_heading=176.0, flap_hz=3.3),
        SplineKeyframe(tns[n_rows // 2], tl_x, y_start + (n_rows // 2) * y_step, 118.0, rest_heading=180.0, flap_hz=3.3),
        SplineKeyframe(tns[-1], tl_x, y_start + (n_rows - 1) * y_step, 118.0, rest_heading=165.0, flap_hz=3.3),
        SplineKeyframe(2.65, scx - 65.0, y_start + (n_rows - 1) * y_step + 105.0, 124.0, rest_heading=82.0, flap_hz=3.2, pitch=24.0),
        SplineKeyframe(3.25, scx + (235.0 if aspect == "16:9" else 175.0), y_start + (n_rows - 1) * y_step - 10.0, 136.0, rest_heading=-16.0, flap_hz=3.3, pitch=27.0),
        SplineKeyframe(t_canyon, vw * 0.5 + (85.0 if aspect == "16:9" else 62.0), vh * 0.57, 156.0, rest_heading=-12.0, flap_hz=3.5, pitch=31.0),
        SplineKeyframe(4.85, vw * 0.5 - (78.0 if aspect == "16:9" else 56.0), vh * 0.50, 196.0, rest_heading=-10.0, flap_hz=3.7, pitch=33.0),
        SplineKeyframe(6.05, vw * 0.5 + (96.0 if aspect == "16:9" else 70.0), vh * 0.47, 218.0, rest_heading=12.0, flap_hz=3.8, pitch=34.0),
        SplineKeyframe(T_OUTRO, vw * 0.5 + 20.0, vh * 0.47, 178.0, rest_heading=16.0, flap_hz=3.4, pitch=28.0),
        SplineKeyframe(8.85, scx + 118.0, y_logo - 24.0, 104.0, rest_heading=-22.0, flap_hz=2.0, pitch=24.0, glide=0.78, stop=True),
        SplineKeyframe(TOTAL_DUR, scx + 118.0, y_logo - 24.0, 104.0, rest_heading=-22.0, flap_hz=1.8, pitch=24.0, glide=0.84, stop=True),
    ]
    return ContinuousSplineTrack(kfs, [HoverOscillation(8.90, TOTAL_DUR, amp_x=3.8, amp_y=3.2, cycles_x=1.5, cycles_y=1.5)], phase0=0.4)


class _ProceduralGallery3D:
    """轻量真 3D 透视走廊引擎：将 2D 名牌原位零误差升维为 64° 侧壁立牌并接通程序化星海画碑与星盘拱门。"""

    Y_FLOOR = -3.10

    def __init__(self, scale: float, aspect: str) -> None:
        self.scale = scale
        self.aspect = aspect
        self.ground_tex = self._make_ground()
        self.edge_tex = np.full((64, 16, 3), (208.0, 164.0, 88.0), dtype=np.float32)
        self.monolith_texs = self._make_procedural_monoliths(scale)
        self.monoliths = self._define_monoliths(len(self.monolith_texs))
        self.arch_zs = [17.5, 29.0, 41.0, 53.0, 64.5]

    @staticmethod
    def _make_ground() -> np.ndarray:
        gw = gh = 512
        im = Image.new("RGB", (gw, gh), (20, 17, 15))
        d = ImageDraw.Draw(im)
        cx = gw // 2
        for off, col, lw in ((int(gw * 0.075), (218, 176, 96), 3), (int(gw * 0.34), (110, 84, 48), 2)):
            d.line((cx - off, 0, cx - off, gh), fill=col, width=lw)
            d.line((cx + off, 0, cx + off, gh), fill=col, width=lw)
        d.line((cx, 0, cx, gh), fill=(250, 226, 162), width=2)
        for ry in range(gh // 8, gh, gh // 4):
            d.polygon([(cx, ry - 12), (cx + 12, ry), (cx, ry + 12), (cx - 12, ry)], fill=(250, 222, 150))
        return np.asarray(im, dtype=np.float32)

    @staticmethod
    def _make_procedural_monoliths(scale: float) -> list[np.ndarray]:
        mw, mh = max(180, _sc(320, scale)), max(270, _sc(480, scale))
        palettes = [((28, 36, 82), (104, 166, 235)), ((56, 26, 78), (202, 118, 212)), ((22, 58, 68), (94, 198, 186)), ((68, 38, 24), (228, 168, 96))]
        out: list[np.ndarray] = []
        yy, xx = np.mgrid[0:mh, 0:mw].astype(np.float32)
        nx = (xx / max(1, mw - 1) - 0.5) * 2.0
        ny = (yy / max(1, mh - 1) - 0.42) * 2.0
        orb = np.exp(-(nx * nx + ny * ny) * 1.9)[..., None]
        for idx, (c0, c1) in enumerate(palettes):
            rgb = np.array(c0, np.float32) + (np.array(c1, np.float32) - np.array(c0, np.float32)) * orb
            im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
            d = ImageDraw.Draw(im)
            d.rectangle((0, 0, mw - 1, mh - 1), outline=(248, 218, 148), width=max(2, _sc(4, scale)))
            m1 = int(mw * 0.05)
            d.rectangle((m1, m1, mw - 1 - m1, mh - 1 - m1), outline=(192, 150, 82), width=max(1, _sc(2, scale)))
            r = int(mw * 0.24)
            d.ellipse((mw // 2 - r, int(mh * 0.45) - r, mw // 2 + r, int(mh * 0.45) + r), outline=(255, 240, 200), width=max(1, _sc(2, scale)))
            out.append(np.asarray(im, dtype=np.float32))
        return out

    def _define_monoliths(self, n_tex: int) -> list[dict[str, float]]:
        items: list[dict[str, float]] = []
        base_x = 3.85 if self.aspect == "16:9" else 2.75
        for k in range(8):
            side = -1 if (k % 2 == 0) else 1
            zc = 19.5 + k * 6.0
            xc = side * base_x
            ang = math.radians(74.0)
            dx, dz = 1.6 * math.cos(ang), 1.6 * math.sin(ang)
            xl, zl = (xc + dx, zc - dz) if side < 0 else (xc - dx, zc + dz)
            xr, zr = (xc - dx, zc + dz) if side < 0 else (xc + dx, zc - dz)
            items.append({"side": side, "z_mid": zc, "xl": xl, "zl": zl, "xr": xr, "zr": zr, "h0": 0.45, "h1": 5.3, "tex": k % n_tex})
        return items

    @staticmethod
    def _warp_quad(frame: np.ndarray, tex: np.ndarray, ptl: np.ndarray, ptr: np.ndarray, pbr: np.ndarray, pbl: np.ndarray, cam_pos: np.ndarray, R_cam: np.ndarray, focal: float, cx_s: float, cy_s: float, opacity: float = 1.0) -> None:
        pts_c = (R_cam @ (np.stack([ptl, ptr, pbr, pbl], axis=0) - cam_pos[None, :]).T).T
        if np.any(pts_c[:, 2] < 0.85):
            return
        H, W = frame.shape[:2]
        dst = np.column_stack([cx_s + pts_c[:, 0] * focal / pts_c[:, 2], cy_s - pts_c[:, 1] * focal / pts_c[:, 2]]).astype(np.float32)
        rx0, ry0 = max(0, int(math.floor(float(dst[:, 0].min()))) - 2), max(0, int(math.floor(float(dst[:, 1].min()))) - 2)
        rx1, ry1 = min(W, int(math.ceil(float(dst[:, 0].max()))) + 3), min(H, int(math.ceil(float(dst[:, 1].max()))) + 3)
        if rx1 <= rx0 or ry1 <= ry0:
            return
        th, tw = tex.shape[:2]
        src = np.array([[0, 0], [tw - 1, 0], [tw - 1, th - 1], [0, th - 1]], dtype=np.float32)
        M = np.array([[1.0, 0.0, -rx0], [0.0, 1.0, -ry0], [0.0, 0.0, 1.0]], np.float64) @ cv2.getPerspectiveTransform(src, dst)
        rw, rh = rx1 - rx0, ry1 - ry0
        warped = cv2.warpPerspective(tex, M, (rw, rh), flags=cv2.INTER_LINEAR)
        mask = cv2.warpPerspective(np.ones((th, tw), np.float32), M, (rw, rh), flags=cv2.INTER_LINEAR)[..., None] * float(opacity)
        roi = frame[ry0:ry1, rx0:rx1]
        frame[ry0:ry1, rx0:rx1] = roi * (1.0 - mask) + warped * mask

    @staticmethod
    def _warp_rgba(frame: np.ndarray, spr: Sprite, ptl: np.ndarray, ptr: np.ndarray, pbr: np.ndarray, pbl: np.ndarray, cam_pos: np.ndarray, R_cam: np.ndarray, focal: float, cx_s: float, cy_s: float, opacity: float = 1.0, flip_y: bool = False) -> None:
        rgb_s, a_s = spr
        if flip_y:
            rgb_s, a_s = rgb_s[::-1], a_s[::-1]
        pts_c = (R_cam @ (np.stack([ptl, ptr, pbr, pbl], axis=0) - cam_pos[None, :]).T).T
        if np.any(pts_c[:, 2] < 0.75):
            return
        H, W = frame.shape[:2]
        dst = np.column_stack([cx_s + pts_c[:, 0] * focal / pts_c[:, 2], cy_s - pts_c[:, 1] * focal / pts_c[:, 2]]).astype(np.float32)
        rx0, ry0 = max(0, int(math.floor(float(dst[:, 0].min()))) - 2), max(0, int(math.floor(float(dst[:, 1].min()))) - 2)
        rx1, ry1 = min(W, int(math.ceil(float(dst[:, 0].max()))) + 3), min(H, int(math.ceil(float(dst[:, 1].max()))) + 3)
        if rx1 <= rx0 or ry1 <= ry0:
            return
        sh, sw = a_s.shape[:2]
        src = np.array([[0, 0], [sw - 1, 0], [sw - 1, sh - 1], [0, sh - 1]], dtype=np.float32)
        M = np.array([[1.0, 0.0, -rx0], [0.0, 1.0, -ry0], [0.0, 0.0, 1.0]], np.float64) @ cv2.getPerspectiveTransform(src, dst)
        rw, rh = rx1 - rx0, ry1 - ry0
        w_pm = cv2.warpPerspective(rgb_s * a_s, M, (rw, rh), flags=cv2.INTER_LINEAR)
        w_a = np.clip(cv2.warpPerspective(a_s[..., 0], M, (rw, rh), flags=cv2.INTER_LINEAR) * float(opacity), 0.0, 1.0)[..., None]
        roi = frame[ry0:ry1, rx0:rx1]
        frame[ry0:ry1, rx0:rx1] = roi * (1.0 - w_a) + w_pm * float(opacity)

    def render_frame(self, w: int, h: int, rel_t: float, dur: float, pack: dict[str, Any], vw: int, vh: int) -> np.ndarray:
        y_fl = self.Y_FLOOR
        p_world = float(smoothstep(min(1.0, max(0.0, rel_t / 1.25))))
        p_gal = float(smoothstep(min(1.0, max(0.0, (rel_t - 0.22) / 1.15))))
        u_fly = min(1.0, max(0.0, rel_t / max(0.2, dur)))

        cam_z = 66.0 * (u_fly ** 1.62)
        sway = math.sin(u_fly * math.pi * 2.0) * (0.72 if self.aspect == "16:9" else 0.48) * p_world
        cam_pos = np.array([sway * 0.6, 0.65 * math.sin(u_fly * math.pi) * p_world, cam_z], dtype=np.float32)
        rr, pr = math.radians(-sway * 3.0), math.radians((-2.0 + 3.0 * u_fly) * p_world)
        cr, sr, cp, sp = math.cos(rr), math.sin(rr), math.cos(pr), math.sin(pr)
        R_cam = np.array([[cr, -sr, 0.0], [sr, cr, 0.0], [0.0, 0.0, 1.0]], np.float32) @ np.array([[1.0, 0.0, 0.0], [0.0, cp, sp], [0.0, -sp, cp]], np.float32)

        focal = (w * 0.74) if self.aspect == "16:9" else (w * 1.05)
        cx_s = w * 0.5
        cy_s = h * (0.50 - (0.02 if self.aspect == "16:9" else 0.04) * p_world)
        hor_y = cy_s - math.tan(pr) * focal

        # Sky + raycast floor
        ys = np.arange(h, dtype=np.float32)[:, None]
        t_sky = np.clip(ys / max(1.0, hor_y), 0.0, 1.0) ** 1.4
        sky_row = np.array([13.0, 11.0, 19.0], np.float32) * (1.0 - t_sky) + np.array([62.0, 44.0, 34.0], np.float32) * t_sky
        glow_h = (np.exp(-(((ys - hor_y) / max(1.0, h * 0.14)) ** 2))) * (np.exp(-(((np.arange(w, dtype=np.float32) - cx_s) / max(1.0, w * 0.36)) ** 2))[None, :])
        frame = np.broadcast_to(sky_row[:, None, :], (h, w, 3)).copy() + glow_h[..., None] * np.array([175.0, 130.0, 68.0], np.float32)

        gy0 = max(0, int(math.floor(hor_y)) - int(h * 0.05))
        if gy0 < h - 1 and p_world > 0.005:
            rx_c = ((np.arange(w, dtype=np.float32) - cx_s) / focal)[None, :]
            ry_c = ((cy_s - np.arange(gy0, h, dtype=np.float32)) / focal)[:, None]
            Rt = R_cam.T
            dx_w = Rt[0, 0] * rx_c + Rt[0, 1] * ry_c + Rt[0, 2]
            dy_w = Rt[1, 0] * rx_c + Rt[1, 1] * ry_c + Rt[1, 2]
            dz_w = Rt[2, 0] * rx_c + Rt[2, 1] * ry_c + Rt[2, 2]
            hit = dy_w < -0.002
            t_ray = np.where(hit, (y_fl - float(cam_pos[1])) / np.minimum(dy_w, -1e-4), 0.0)
            hit &= t_ray > 0.1
            if np.any(hit):
                xw = float(cam_pos[0]) + dx_w * t_ray
                zw = float(cam_pos[2]) + dz_w * t_ray
                gh_t, gw_t = self.ground_tex.shape[:2]
                mx = np.clip((xw / 11.4) + 0.5, 0.0, 1.0) * (gw_t - 1)
                my = ((zw % 12.0) / 12.0) * (gh_t - 1)
                samp = cv2.remap(self.ground_tex, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
                frame[gy0:][hit] = samp[hit]

        if p_world < 0.999:
            pe = pack["parch_empty"]
            if p_world <= 0.001:
                frame = pe.copy()
            else:
                portal = (np.exp(-(((np.arange(h, dtype=np.float32) - hor_y) / (h * 0.62)) ** 2))[:, None]) * (np.exp(-(((np.arange(w, dtype=np.float32) - cx_s) / (w * 0.62)) ** 2))[None, :])
                tb = np.clip(p_world * 1.34 - (1.0 - portal) * 0.34 * (1.0 - p_world), 0.0, 1.0)
                wb = (tb * tb * (3.0 - 2.0 * tb))[..., None]
                frame = pe * (1.0 - wb) + frame * wb
            lop = 1.0 - float(smoothstep(min(1.0, rel_t / 0.50)))
            if lop > 0.01:
                lx, yt, yb, lw_p = pack["tl_line"]
                ov = frame.copy()
                cv2.line(ov, (lx, yt), (lx, yb), tuple(float(x) for x in COL_GOLD_ANTIQUE), lw_p, cv2.LINE_AA)
                frame = frame * (1.0 - lop) + ov * lop

        z0_ref = 8.0
        crafts: list[dict[str, Any]] = []
        n_r = len(pack["rows"])
        for idx, (r_spr, cx_px, cy_px) in enumerate(pack["rows"]):
            pc = float(smoothstep(min(1.0, max(0.0, (rel_t - idx * 0.025) / 0.88))))
            sh_p, sw_p = r_spr[1].shape[:2]
            x0_w = (cx_px - w * 0.5) * z0_ref / focal
            y0_w = (h * 0.5 - cy_px) * z0_ref / focal
            hw0 = ((sw_p - 1) * 0.5) * z0_ref / focal
            hh0 = ((sh_p - 1) * 0.5) * z0_ref / focal
            side = -1.0 if (idx % 2 == 0) else 1.0
            xc = x0_w * (1.0 - pc) + side * (3.95 if self.aspect == "16:9" else 2.82) * pc
            yc = y0_w * (1.0 - pc) + (y_fl + 2.3 + 1.3 * (1.0 - idx / max(1, n_r - 1))) * pc
            zc = z0_ref * (1.0 - pc) + (6.4 + idx * 1.75) * pc
            hw, hh = hw0 * (1.0 - 0.22 * pc), hh0 * (1.0 + 0.14 * pc)
            yaw = math.radians(-side * 64.0) * pc
            dx_w, dz_w = hw * math.cos(yaw), hw * math.sin(yaw)
            crafts.append({
                "z_mid": zc, "spr": r_spr, "pc": pc, "side": int(side),
                "ptl": np.array([xc - dx_w, yc + hh, zc - dz_w], np.float32),
                "ptr": np.array([xc + dx_w, yc + hh, zc + dz_w], np.float32),
                "pbr": np.array([xc + dx_w, yc - hh, zc + dz_w], np.float32),
                "pbl": np.array([xc - dx_w, yc - hh, zc - dz_w], np.float32),
            })

        elems: list[tuple[float, str, Any]] = []
        if p_gal > 0.02:
            for za in self.arch_zs:
                if za >= cam_z + 1.0:
                    elems.append((za, "arch", za))
            for m in self.monoliths:
                if m["z_mid"] + 2.0 >= cam_z + 0.9:
                    elems.append((m["z_mid"], "mono", m))
        for ci in crafts:
            if ci["z_mid"] + 1.6 >= cam_z + 0.75:
                elems.append((ci["z_mid"], "craft", ci))

        op_hdr = 1.0 - float(smoothstep(min(1.0, max(0.0, (rel_t - 0.75) / 0.65))))
        if op_hdr > 0.01:
            p_h = float(smoothstep(min(1.0, rel_t / 1.0)))
            for key, dz, dy in (("title", 1.6, 1.4), ("sub", 1.6, 1.3), ("invite", -2.4, -0.9)):
                spr_h, cx_h, cy_h, bop = pack[key]
                zh = z0_ref + dz * p_h
                if zh >= cam_z + 0.85:
                    elems.append((zh, "hdr", (spr_h, cx_h, cy_h, bop * op_hdr, zh, dy * p_h)))

        elems.sort(key=lambda it: it[0], reverse=True)
        for _, kind, pl in elems:
            if kind == "arch":
                za = float(pl)
                R = 4.25 if self.aspect == "16:9" else 2.95
                angs = np.linspace(0.0, math.pi, 36, dtype=np.float32)
                pts_w = np.column_stack([R * np.cos(angs), (y_fl + 2.6 + R * np.sin(angs)) * p_gal + y_fl * (1.0 - p_gal), np.full_like(angs, za)])
                pts_c = (R_cam @ (pts_w - cam_pos[None, :]).T).T
                if np.all(pts_c[:, 2] > 0.9):
                    sx = cx_s + pts_c[:, 0] * focal / pts_c[:, 2]
                    sy = cy_s - pts_c[:, 1] * focal / pts_c[:, 2]
                    cv2.polylines(frame, [np.column_stack([sx, sy]).astype(np.int32)], False, (246.0, 218.0, 148.0), max(1, _sc(2.4, self.scale)), cv2.LINE_AA)
            elif kind == "mono":
                m = pl
                y0, y1 = y_fl + m["h0"] * p_gal, y_fl + m["h1"] * p_gal
                self._warp_quad(
                    frame, self.monolith_texs[int(m["tex"])],
                    np.array([m["xl"], y1, m["zl"]], np.float32), np.array([m["xr"], y1, m["zr"]], np.float32),
                    np.array([m["xr"], y0, m["zr"]], np.float32), np.array([m["xl"], y0, m["zl"]], np.float32),
                    cam_pos, R_cam, focal, cx_s, cy_s, opacity=p_gal,
                )
            elif kind == "craft":
                ci = pl
                if ci["pc"] > 0.15 and p_world > 0.15:
                    ptl, ptr, pbr, pbl = ci["ptl"], ci["ptr"], ci["pbr"], ci["pbl"]
                    self._warp_rgba(
                        frame, ci["spr"],
                        np.array([ptl[0], 2.0 * y_fl - pbl[1], ptl[2]], np.float32),
                        np.array([ptr[0], 2.0 * y_fl - pbr[1], ptr[2]], np.float32),
                        np.array([pbr[0], 2.0 * y_fl - ptr[1], pbr[2]], np.float32),
                        np.array([pbl[0], 2.0 * y_fl - ptl[1], pbl[2]], np.float32),
                        cam_pos, R_cam, focal, cx_s, cy_s, opacity=0.18 * ci["pc"] * p_world, flip_y=True,
                    )
                self._warp_rgba(frame, ci["spr"], ci["ptl"], ci["ptr"], ci["pbr"], ci["pbl"], cam_pos, R_cam, focal, cx_s, cy_s, opacity=1.0)
            elif kind == "hdr":
                spr_h, cx_h, cy_h, oph, zh, dy_o = pl
                sh_h, sw_h = spr_h[1].shape[:2]
                x0_h, y0_h = (cx_h - w * 0.5) * z0_ref / focal, (h * 0.5 - cy_h) * z0_ref / focal + dy_o
                hw_h, hh_h = ((sw_h - 1) * 0.5) * z0_ref / focal, ((sh_h - 1) * 0.5) * z0_ref / focal
                self._warp_rgba(
                    frame, spr_h,
                    np.array([x0_h - hw_h, y0_h + hh_h, zh], np.float32), np.array([x0_h + hw_h, y0_h + hh_h, zh], np.float32),
                    np.array([x0_h + hw_h, y0_h - hh_h, zh], np.float32), np.array([x0_h - hw_h, y0_h - hh_h, zh], np.float32),
                    cam_pos, R_cam, focal, cx_s, cy_s, opacity=oph,
                )

        if p_world > 0.1:
            rng = np.random.default_rng(303)
            pts_sp = np.column_stack([rng.uniform(-3.8, 3.8, 56), rng.uniform(y_fl + 0.5, y_fl + 9.5, 56), rng.uniform(5.0, 72.0, 56)]).astype(np.float32)
            vc = (R_cam @ (pts_sp - cam_pos[None, :]).T).T
            vc = vc[vc[:, 2] > 1.2]
            if len(vc) > 0:
                add_glow_points(frame, (cx_s + vc[:, 0] * focal / vc[:, 2]) / self.scale, (cy_s - vc[:, 1] * focal / vc[:, 2]) / self.scale, np.clip(6.0 / vc[:, 2], 0.2, 1.2) * p_world, COL_GOLD_PALE, glow_sigma=5.0, scale=self.scale)

        bp = float(smoothstep(min(1.0, max(0.0, (rel_t - (dur - 0.55)) / 0.55))))
        if bp > 0.005:
            flare = ((np.exp(-(((np.arange(h, dtype=np.float32) - cy_s) / (h * 0.55)) ** 2)))[:, None] * (np.exp(-(((np.arange(w, dtype=np.float32) - cx_s) / (w * 0.55)) ** 2)))[None, :])[..., None] * (bp * 0.85)
            frame = frame * (1.0 - flare) + np.array([253.0, 246.0, 232.0], np.float32) * flare

        return np.clip(frame, 0.0, 255.0).astype(np.float32)


def _build_pack(w: int, h: int, scale: float, aspect: str, scx: float, c: dict[str, Any]) -> dict[str, Any]:
    pe = apply_camera_bg(_make_parchment(w, h, 501), 1.0, 0.0, 0.0, scale)
    hty, hsy, y_start, y_step, tl_x, inv_y = _roster_metrics(aspect, scx)
    t_spr = to_sprite(render_text_image([(c["roster_title"], FONT_SERIF_LIGHT, _sc(52 if aspect == "16:9" else 46, scale), (*COL_INK_DARK, 255))], pad=4, fallbacks=FONT_FALLBACKS))
    s_spr = to_sprite(render_text_image([(c["roster_sub"], FONT_WENKAI, _sc(24 if aspect == "16:9" else 23, scale), (*COL_INK_MUTED, 240))], pad=3, fallbacks=FONT_FALLBACKS))
    inv_im = render_text_image([(c["invite_text"], FONT_WENKAI, _sc(23 if aspect == "16:9" else 21, scale), (*COL_GOLD_PALE, 255))], pad=2, fallbacks=FONT_FALLBACKS)
    bw, bh = inv_im.width + _sc(56, scale), inv_im.height + _sc(22, scale)
    pill = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle((1, 1, bw - 2, bh - 2), radius=bh // 2, fill=(59, 50, 38, 242), outline=(*COL_GOLD_LIGHT, 225), width=max(1, _sc(1.8, scale)))
    pill.alpha_composite(inv_im, (_sc(28, scale), _sc(11, scale)))
    inv_spr = to_sprite(pill)

    rows = _build_member_rows(c["members"], aspect, scale)

    def exact_px(spr: Sprite, cx_v: float, cy_v: float) -> tuple[float, float]:
        sh, sw = spr[1].shape[:2]
        x0, y0 = int(round(cx_v * scale - sw / 2)), int(round(cy_v * scale - sh / 2))
        return x0 + (sw - 1) * 0.5, y0 + (sh - 1) * 0.5

    return {
        "parch_empty": pe,
        "tl_line": (_sc(tl_x, scale), _sc(y_start, scale), _sc(y_start + y_step * (len(rows) - 1), scale), max(2, _sc(3.0, scale))),
        "title": (t_spr, *exact_px(t_spr, scx, hty), 1.0),
        "sub": (s_spr, *exact_px(s_spr, scx, hsy), 0.92),
        "invite": (inv_spr, *exact_px(inv_spr, scx, inv_y), 1.0),
        "rows": [(r, *exact_px(r, scx, y_start + idx * y_step)) for idx, r in enumerate(rows)],
        "raw_rows": rows,
        "raw_hdrs": (t_spr, s_spr, inv_spr),
    }


def _worker_seg1(seg_out: str, cfg: dict[str, Any]) -> None:
    cv2.setNumThreads(1)
    w, h, fps, scale, aspect = cfg["w"], cfg["h"], cfg["fps"], cfg["scale"], cfg["aspect"]
    _vw, _vh, scx, _scy = _layout(aspect)
    t0, t1 = SEG_BOUNDS["seg1_cascade"]
    f0, f1 = int(round(t0 * fps)), int(round(t1 * fps))
    c = cfg["text"]

    pack = _build_pack(w, h, scale, aspect, scx, c)
    rows = pack["raw_rows"]
    t_spr, s_spr, inv_spr = pack["raw_hdrs"]
    hty, hsy, y_start, y_step, tl_x, inv_y = _roster_metrics(aspect, scx)
    tns = _node_times(len(rows))

    bf = ButterflyWingRig(tex_size=max(120, _sc(220, scale)))
    trk = _build_shared_track(aspect, len(rows))

    proc = open_video_writer(seg_out, w, h, fps, crf=20 if cfg["draft"] else 16, preset="veryfast" if cfg["draft"] else "fast", gop=fps, encoder=cfg["encoder"])
    prog = SegmentProgress("seg1_cascade", f1 - f0)
    try:
        for i in range(f1 - f0):
            t = (f0 + i) / fps
            frame = pack["parch_empty"].copy()
            ah = ease_out(seg_progress(t, 0.0, 0.35))
            blit_sprite(frame, t_spr, scx, hty, opacity=ah, scale=scale)
            blit_sprite(frame, s_spr, scx, hsy, opacity=ah * 0.92, scale=scale)

            if t >= tns[0]:
                lp = seg_progress(t, tns[0], tns[-1])
                cv2.line(frame, (_sc(tl_x, scale), _sc(y_start, scale)), (_sc(tl_x, scale), _sc(y_start + y_step * (len(rows) - 1) * lp, scale)), tuple(float(x) for x in COL_GOLD_ANTIQUE), max(2, _sc(3.0, scale)), cv2.LINE_AA)

            for idx, r_spr in enumerate(rows):
                tn = tns[idx]
                if t < tn + 0.10:
                    continue
                rp = ease_out(seg_progress(t, tn + 0.10, tn + 0.50))
                blit_sprite(frame, r_spr, scx - (1.0 - rp) * 28.0, y_start + idx * y_step, opacity=rp, scale=scale)

            ip = ease_out(seg_progress(t, tns[-1] + 0.15, tns[-1] + 0.65))
            if ip > 0.005:
                blit_sprite(frame, inv_spr, scx, inv_y + (1.0 - ip) * 14.0, opacity=ip, scale=scale)

            for idx, tn in enumerate(tns):
                if tn <= t <= tn + 0.54:
                    draw_touch_ripple_roi(frame, tl_x, y_start + idx * y_step, seg_progress(t, tn, tn + 0.54), scale, max_r_v=90.0)

            bf.draw_track(frame, trk, t, scale, t_min=0.0)
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(i + 1)
    finally:
        close_video_writer(proc)


def _worker_seg2(seg_out: str, cfg: dict[str, Any]) -> None:
    cv2.setNumThreads(1)
    w, h, fps, scale, aspect = cfg["w"], cfg["h"], cfg["fps"], cfg["scale"], cfg["aspect"]
    vw, vh, scx, scy = _layout(aspect)
    t_canyon, t1 = SEG_BOUNDS["seg2_corridor_outro"]
    f0, f1 = int(round(t_canyon * fps)), int(round(t1 * fps))
    c = cfg["text"]
    canyon_dur = T_OUTRO - t_canyon

    pack = _build_pack(w, h, scale, aspect, scx, c)
    gal3d = _ProceduralGallery3D(scale, aspect)
    parch_out = _make_parchment(w, h, 606)

    brand = to_sprite(render_text_image([(c["brand_name"], FONT_SERIF_LIGHT, _sc(54 if aspect == "16:9" else 50, scale), (*COL_INK_DARK, 255))], pad=4, fallbacks=FONT_FALLBACKS))
    url_im = render_gradient_text(c["domain_url"], FONT_SERIF_LIGHT, _sc(104 if aspect == "16:9" else 76, scale), COL_GOLD_RICH, (138, 100, 44), pad=6, fallbacks=FONT_FALLBACKS)
    url_spr = glow_sprite(url_im, COL_GOLD_LIGHT, max(2.0, 10.0 * scale), 0.22, shadow=True, shadow_radius=max(2.0, 6.0 * scale), shadow_strength=0.18)

    # 搜索框 + 动态实测文本宽度贴合闪烁光标
    sb_w, sb_h = _sc(735.0, scale), _sc(78.0, scale)
    sb_im = Image.new("RGBA", (sb_w, sb_h), (0, 0, 0, 0))
    sbd = ImageDraw.Draw(sb_im)
    sbd.rounded_rectangle((1, 1, sb_w - 2, sb_h - 2), radius=sb_h // 2, fill=(254, 250, 242, 248), outline=(*COL_GOLD_ANTIQUE, 220), width=max(1, _sc(2.2, scale)))
    mx, my, mr = _sc(46.0, scale), sb_h // 2 - _sc(2, scale), _sc(12.0, scale)
    sbd.ellipse((mx - mr, my - mr, mx + mr, my + mr), outline=(*COL_GOLD_ANTIQUE, 240), width=max(1, _sc(2.4, scale)))
    sbd.line((mx + int(mr * 0.72), my + int(mr * 0.72), mx + int(mr * 1.45), my + int(mr * 1.45)), fill=(*COL_GOLD_ANTIQUE, 240), width=max(1, _sc(2.6, scale)))
    sb_txt = render_text_image(
        [(c["search_prefix"], FONT_WENKAI, _sc(27, scale), (*COL_INK_MID, 235)), (c["domain_url"], FONT_SERIF_LIGHT, _sc(30, scale), (*COL_INK_DARK, 255))],
        pad=2, fallbacks=FONT_FALLBACKS,
    )
    sb_tx = _sc(84.0, scale)
    sb_im.alpha_composite(sb_txt, (sb_tx, (sb_h - sb_txt.height) // 2))
    caret_dx_v = (sb_tx + sb_txt.width + _sc(5.0, scale) - sb_w * 0.5) / scale
    sb_spr = glow_sprite(sb_im, (100, 80, 52), max(1.0, 2.0 * scale), 0.0, shadow=True, shadow_radius=max(2.0, 10.0 * scale), shadow_strength=0.22)

    cta_t = render_text_image([(c["cta_label"], FONT_SERIF_LIGHT, _sc(30 if aspect == "16:9" else 28, scale), (*COL_GOLD_PALE, 255))], pad=2, fallbacks=FONT_FALLBACKS)
    cw_p, ch_p = cta_t.width + _sc(72, scale), cta_t.height + _sc(26, scale)
    cta_im = Image.new("RGBA", (cw_p, ch_p), (0, 0, 0, 0))
    ImageDraw.Draw(cta_im).rounded_rectangle((1, 1, cw_p - 2, ch_p - 2), radius=ch_p // 2, fill=(59, 50, 38, 244), outline=(*COL_GOLD_LIGHT, 235), width=max(1, _sc(2, scale)))
    cta_im.alpha_composite(cta_t, (_sc(36, scale), _sc(13, scale)))
    cta_spr = to_sprite(cta_im)

    y_brand, y_url, y_bar, y_cta = (320.0, 465.0, 615.0, 755.0) if aspect == "16:9" else (615.0, 780.0, 960.0, 1135.0)
    bf = ButterflyWingRig(tex_size=max(120, _sc(220, scale)))
    trk = _build_shared_track(aspect, len(c["members"]))

    proc = open_video_writer(seg_out, w, h, fps, crf=20 if cfg["draft"] else 16, preset="veryfast" if cfg["draft"] else "fast", gop=fps, encoder=cfg["encoder"])
    prog = SegmentProgress("seg2_corridor_outro", f1 - f0)
    try:
        for i in range(f1 - f0):
            t = (f0 + i) / fps
            rel_c = t - t_canyon
            c_frame = gal3d.render_frame(w, h, min(canyon_dur, rel_c), canyon_dur, pack, vw, vh) if t < T_OUTRO + 0.45 else None
            if t < T_OUTRO:
                frame = c_frame
            else:
                rel = t - T_OUTRO
                cz = 1.07 - 0.07 * ease_out(seg_progress(rel, 0.0, 1.10))
                of = apply_camera_bg(parch_out, cz, 0.0, 0.0, scale)
                p1 = ease_out(seg_progress(rel, 0.05, 0.55))
                p2 = ease_out(seg_progress(rel, 0.25, 0.80))
                p3 = ease_out(seg_progress(rel, 0.45, 0.98))
                cam_blit(of, brand, scx, y_brand + (1.0 - p1) * 16.0, cz, 0.0, 0.0, scx, scy, opacity=p1, scale=scale)
                cam_blit(of, url_spr, scx, y_url + (1.0 - p2) * 18.0, cz, 0.0, 0.0, scx, scy, opacity=p2, scale=scale)
                if 0.85 <= rel <= 2.05:
                    px_u, py_u, ez_u = cam_project(scx, y_url, cz, 0.0, 0.0, scx, scy)
                    apply_diagonal_sheen_roi(of, px_u, py_u, 720.0 * ez_u, 140.0 * ez_u, seg_progress(rel, 0.85, 2.05), scale, intensity=0.35)
                by_cur = y_bar + (1.0 - p3) * 18.0
                cam_blit(of, sb_spr, scx, by_cur, cz, 0.0, 0.0, scx, scy, opacity=p3, scale=scale)
                if p3 > 0.9 and (int(rel * 2.4) % 2 == 0):
                    px_k, py_k, ez_k = cam_project(scx + caret_dx_v, by_cur, cz, 0.0, 0.0, scx, scy)
                    cv2.line(of, (_sc(px_k, scale), _sc(py_k - 17.5 * ez_k, scale)), (_sc(px_k, scale), _sc(py_k + 17.5 * ez_k, scale)), tuple(float(x) for x in COL_GOLD_ANTIQUE), max(2, _sc(2.5, scale)), cv2.LINE_AA)
                cam_blit(of, cta_spr, scx, y_cta + (1.0 - p3) * 18.0, cz, 0.0, 0.0, scx, scy, opacity=p3, scale=scale)
                if c_frame is not None and rel < 0.45:
                    xf = float(smoothstep(rel / 0.45))
                    frame = c_frame * (1.0 - xf) + of * xf
                else:
                    frame = of

            bf.draw_track(frame, trk, t, scale, t_min=0.0)
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(i + 1)
    finally:
        close_video_writer(proc)


def _synth_audio(wav_path: str, n_rows: int, sr: int = 48000) -> str:
    n = int(round(TOTAL_DUR * sr))
    t = np.arange(n, dtype=np.float32) / float(sr)
    pad = (0.08 * np.sin(2.0 * np.pi * 220.0 * t) + 0.07 * np.sin(2.0 * np.pi * 329.63 * t + 0.4)) * (np.sin(np.pi * np.clip(t / TOTAL_DUR, 0.0, 1.0)) ** 0.35)
    out = np.stack([pad, pad], axis=1).astype(np.float32)

    scale_notes = [523.25, 587.33, 659.25, 783.99, 880.00, 1046.50, 1174.66]
    for idx, tn in enumerate(_node_times(n_rows)):
        bell = synth_celesta_bell(sr, freq=scale_notes[idx % len(scale_notes)], gain=0.20, pan=-0.25 + 0.1 * idx)
        i0 = int(round(tn * sr))
        out[i0 : min(n, i0 + len(bell))] += bell[: max(0, min(n, i0 + len(bell)) - i0)]

    fly = synth_corridor_flythrough(sr, duration=T_OUTRO - SEG_BOUNDS["seg2_corridor_outro"][0], gain=0.24)
    j0 = int(round(SEG_BOUNDS["seg2_corridor_outro"][0] * sr))
    out[j0 : min(n, j0 + len(fly))] += fly[: max(0, min(n, j0 + len(fly)) - j0)]
    k0 = int(round(T_OUTRO * sr))
    chime = synth_celesta_bell(sr, freq=1318.5, duration=0.8, gain=0.22)
    out[k0 : min(n, k0 + len(chime))] += chime[: max(0, min(n, k0 + len(chime)) - k0)]

    write_wav_stereo(wav_path, normalize_peak(out, 0.92), sr=sr)
    return wav_path


def main() -> None:
    ap = argparse.ArgumentParser(description="时间轴纵列涟漪唤醒与零点击飞行中 2D->3D 星海长廊穿梭模板")
    ap.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9")
    ap.add_argument("--res", choices=["1080p", "4k"], default="1080p")
    ap.add_argument("--config", default="")
    ap.add_argument("--init-config", default="")
    ap.add_argument("-o", "--output", default="/tmp/ripple_cascade_3d_corridor_demo.mp4")
    add_incremental_args(ap)
    args = ap.parse_args()

    if args.init_config:
        with open(args.init_config, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
        print(f"Wrote default config -> {args.init_config}")
        return

    text_cfg = dict(DEFAULT_CONFIG)
    if args.config:
        with open(args.config, "r", encoding="utf-8") as f:
            text_cfg.update(json.load(f))

    base_w, base_h = (1920, 1080) if args.aspect == "16:9" else (1080, 1920)
    mult = 2 if (args.res == "4k" and not args.draft) else 1
    prof = build_render_profile(args, width=base_w * mult, height=base_h * mult, fps=60, draft_scale=0.5, draft_fps=30)
    prof.scale = prof.width / float(base_w)

    renderer = IncrementalRenderer(args.output, cache_dir=args.cache_dir or None)
    os.makedirs(renderer.cache_dir, exist_ok=True)
    wav_path = _synth_audio(os.path.join(renderer.cache_dir, "corridor_audio.wav"), len(text_cfg["members"]))

    w_cfg = {"w": prof.width, "h": prof.height, "fps": prof.fps, "scale": prof.scale, "aspect": args.aspect, "encoder": prof.encoder, "draft": prof.draft, "text": text_cfg}
    specs = [
        SegmentSpec("seg1_cascade", fingerprint={"v": 1, "c": w_cfg}, worker_fn=_worker_seg1, worker_args=(w_cfg,)),
        SegmentSpec("seg2_corridor_outro", fingerprint={"v": 1, "c": w_cfg}, worker_fn=_worker_seg2, worker_args=(w_cfg,)),
    ]
    renderer.run(specs, only_segments=parse_segments_arg(args.segments), force=args.force, workers=prof.workers, audio_path=wav_path, audio_duration=TOTAL_DUR)


if __name__ == "__main__":
    main()
