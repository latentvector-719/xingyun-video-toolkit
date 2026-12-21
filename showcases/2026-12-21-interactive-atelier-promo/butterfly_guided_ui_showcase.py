#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真 3D 飞蝶导览与因果涟漪 UI 交互合成模板（横竖同源双画幅 16:9 & 9:16，通用脱敏版）。

核心技术特征（总长 10.2s，3 段多核增量缓存，零外部素材直接运行）：
  1. seg1 (0.0–2.8s)：星盘暗金画布破茧 -> 弧形流光画卷揭幕转入暖调羊皮纸手账主页；
  2. seg2 (2.8–6.6s)：严格因果交互时序（Touch -> Ripple -> +0.18s Animation）——
     3D 绕 Y 轴翻牌 + 大特写平滑拉远运镜（cam_focus） -> 飞蝶先触达右侧绽放双环涟漪，再滑入复古纪念票根；
  3. seg3 (6.6–10.2s)：点触起转黑胶唱盘（点触前 0° 静止 + 播放三角 ▶ + 待机频谱；飞蝶轻点盘缘后 C¹ 指数加速起转 + 切换 || + 唤醒频谱 + 古铜金 Alpha 混合高对比同心声波圆环），末尾以「悬停轻驻 -> 微沉蓄力 -> 非线性加速弧线」离场。

用法：
  # 1. 无外部素材试跑横版 / 竖版草稿预览
  .venv/bin/python showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py --draft --workers 3 -o /tmp/bf_ui_16x9.mp4
  .venv/bin/python showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py --aspect 9:16 --draft --workers 3 -o /tmp/bf_ui_9x16.mp4

  # 2. 导出 JSON 自定义品牌名、卡片与唱片文案
  .venv/bin/python showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py --init-config my_ui_promo.json
  .venv/bin/python showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py --config my_ui_promo.json --res 4k --encoder hevc -o ui_promo_4k.mp4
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
    add_radial_glow_roi,
    apply_camera_bg,
    apply_diagonal_sheen_roi,
    blit_sprite,
    build_render_profile,
    cam_blit,
    cam_focus,
    cam_project,
    close_video_writer,
    draw_touch_ripple_roi,
    ease_in_out,
    ease_out,
    glow_sprite,
    make_vignette,
    normalize_peak,
    open_video_writer,
    parse_segments_arg,
    render_text_image,
    rotate_sprite_rgba,
    scale_sprite,
    seg_progress,
    smoothstep,
    synth_card_flip_swish,
    synth_celesta_bell,
    to_sprite,
    warp_sprite_3d_y,
    write_wav_stereo,
)

COL_PARCH_LIGHT = (250, 245, 236)
COL_PARCH_EDGE = (237, 224, 200)
COL_INK_DARK = (59, 50, 38)
COL_INK_MID = (92, 70, 50)
COL_INK_MUTED = (126, 106, 82)
COL_GOLD_ANTIQUE = (176, 141, 87)
COL_GOLD_RICH = (201, 162, 39)
COL_GOLD_LIGHT = (242, 209, 139)
COL_GOLD_PALE = (250, 235, 198)
COL_CRIMSON = (116, 35, 31)

FONT_FALLBACKS = (FONT_WENKAI, FONT_SERIF_LIGHT, FONT_SYM)
SEG_BOUNDS = {
    "seg1_reveal": (0.0, 2.8),
    "seg2_card_ticket": (2.8, 6.6),
    "seg3_vinyl": (6.6, 10.2),
}
TOTAL_DUR = 10.2

DEFAULT_CONFIG: dict[str, Any] = {
    "awaken_subtitle": "一缕星光  ·  唤醒线上创意手账空间",
    "brand_title": "Starlight Atelier",
    "hero_headline": "把纪念与旋律收进指尖手账",
    "hero_badge": "atelier-demo.example  ·  在线交互空间",
    "card_header": "抽取一张限定星尘纪念卡",
    "ticket_header": "领走你的专属哈希校验票根",
    "card_serial": "26A-018",
    "ticket_quote": "在漫长夜色里点亮一盏星灯，把每一次重逢写成永恒的坐标。",
    "vinyl_header": "点亮一张原创纪念黑胶",
    "song_title": "星海航迹",
    "song_credits": "词曲 创意工坊音频组  ·  收录于线上黑胶馆",
}


def _sc(v: float, scale: float) -> int:
    return max(1, int(round(v * scale)))


def _layout(aspect: str) -> tuple[int, int, float, float]:
    return (1920, 1080, 960.0, 540.0) if aspect == "16:9" else (1080, 1920, 540.0, 940.0)


def _make_parchment(w: int, h: int, seed: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / max(1, w - 1) - 0.5) * 2.0
    ny = (yy / max(1, h - 1) - 0.5) * 2.0
    t = (np.clip(np.sqrt(nx * nx * 0.85 + ny * ny * 0.95) / 1.25, 0.0, 1.0) ** 1.35)[..., None]
    bg = np.array(COL_PARCH_LIGHT, np.float32) * (1.0 - t) + np.array(COL_PARCH_EDGE, np.float32) * t
    rng = np.random.default_rng(seed)
    bg += rng.normal(0.0, 1.4, size=(h, w, 1)).astype(np.float32)
    return np.clip(bg * make_vignette(w, h, strength=0.07, power=2.0), 0.0, 255.0).astype(np.float32)


def _make_nebula_bg(w: int, h: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / max(1, w - 1) - 0.5) * 2.0
    ny = (yy / max(1, h - 1) - 0.46) * 2.0
    glow = np.exp(-(nx * nx * 0.72 + ny * ny * 0.85) * 1.65)[..., None]
    bg = np.array([15.0, 12.0, 9.0], np.float32) + np.array([86.0, 58.0, 26.0], np.float32) * glow
    return np.clip(bg, 0.0, 255.0).astype(np.float32)


def _blend_scroll_reveal(dark_f: np.ndarray, parch_f: np.ndarray, progress: float) -> np.ndarray:
    if progress <= 0.001:
        return dark_f
    if progress >= 0.999:
        return parch_f
    h, w = dark_f.shape[:2]
    u = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    dist = u * 0.72 + (1.0 - v) * 0.42 + 0.10 * np.sin((v - 0.5) * math.pi)
    front = progress * 1.48 - 0.12
    t = np.clip((front - dist + 0.11) / 0.22, 0.0, 1.0)
    mask = (t * t * (3.0 - 2.0 * t))[..., None]
    ribbon = (np.exp(-(((dist - front) / 0.048) ** 2)) * max(0.0, 1.0 - abs(progress - 0.5) * 1.25))[..., None]
    out = dark_f * (1.0 - mask) + parch_f * mask
    return np.clip(out + np.array([255.0, 238.0, 192.0], np.float32) * (ribbon * 0.65), 0.0, 255.0)


def _text_spr(txt: str, font: str, size_v: float, col: tuple[int, int, int], scale: float) -> Sprite:
    im = render_text_image([(txt, font, _sc(size_v, scale), (*col, 255))], pad=max(3, _sc(5, scale)), fallbacks=FONT_FALLBACKS)
    return to_sprite(im)


def _build_procedural_card_pair(cw_v: float, ch_v: float, serial: str, scale: float) -> tuple[Sprite, Sprite]:
    cw, ch = _sc(cw_v, scale), _sc(ch_v, scale)
    rad = _sc(20, scale)

    # Card back
    back = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    bd = ImageDraw.Draw(back)
    bd.rounded_rectangle((0, 0, cw - 1, ch - 1), radius=rad, fill=(46, 37, 26, 255), outline=(*COL_GOLD_ANTIQUE, 220), width=max(1, _sc(2.2, scale)))
    m = _sc(14, scale)
    bd.rounded_rectangle((m, m, cw - 1 - m, ch - 1 - m), radius=max(4, rad - _sc(6, scale)), outline=(*COL_GOLD_LIGHT, 130), width=1)
    bd.ellipse((cw // 2 - cw // 5, ch // 2 - cw // 5, cw // 2 + cw // 5, ch // 2 + cw // 5), outline=(*COL_GOLD_LIGHT, 210), width=max(1, _sc(2, scale)))

    # Card front (procedural celestial illustration)
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    nx = (xx / max(1, cw - 1) - 0.5) * 2.0
    ny = (yy / max(1, ch - 1) - 0.35) * 2.0
    orb = np.exp(-(nx * nx + ny * ny) * 2.2)[..., None]
    rgb = np.array([34.0, 28.0, 62.0], np.float32) + np.array([156.0, 114.0, 178.0], np.float32) * orb
    base = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), radius=rad, fill=255)
    front = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    front.paste(base, (0, 0), mask)
    fd = ImageDraw.Draw(front)
    fd.rounded_rectangle((1, 1, cw - 2, ch - 2), radius=rad, outline=(*COL_GOLD_LIGHT, 230), width=max(1, _sc(2.5, scale)))
    r_moon = int(cw * 0.22)
    fd.ellipse((cw // 2 - r_moon, int(ch * 0.36) - r_moon, cw // 2 + r_moon, int(ch * 0.36) + r_moon), outline=(255, 240, 200, 220), width=max(1, _sc(2.0, scale)))
    lbl = render_text_image([(f"NO. {serial}", FONT_SERIF_LIGHT, _sc(cw_v * 0.062, scale), (*COL_GOLD_PALE, 245))], pad=2, fallbacks=FONT_FALLBACKS)
    front.alpha_composite(lbl, ((cw - lbl.width) // 2, int(ch * 0.82)))

    return (
        glow_sprite(back, COL_GOLD_ANTIQUE, max(2.0, 8.0 * scale), 0.15, shadow=True, shadow_radius=max(3.0, 12.0 * scale), shadow_strength=0.36),
        glow_sprite(front, COL_GOLD_LIGHT, max(2.0, 8.0 * scale), 0.18, shadow=True, shadow_radius=max(3.0, 12.0 * scale), shadow_strength=0.36),
    )


def _build_ticket_sprite(tw_v: float, th_v: float, serial: str, quote: str, scale: float) -> Sprite:
    tw, th = _sc(tw_v, scale), _sc(th_v, scale)
    im = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rad = _sc(16, scale)
    d.rounded_rectangle((0, 0, tw - 1, th - 1), radius=rad, fill=(252, 247, 237, 255), outline=(*COL_GOLD_ANTIQUE, 215), width=max(1, _sc(2.0, scale)))
    notch_y = int(th * 0.64)
    for dx in range(_sc(22, scale), tw - _sc(22, scale), _sc(10, scale)):
        d.line((dx, notch_y, dx + _sc(5, scale), notch_y), fill=(*COL_GOLD_ANTIQUE, 130), width=1)
    hdr = render_text_image([(f"STARLIGHT TICKET · NO. {serial}", FONT_SERIF_LIGHT, _sc(tw_v * 0.042, scale), (*COL_INK_MID, 240))], pad=2, fallbacks=FONT_FALLBACKS)
    im.alpha_composite(hdr, ((tw - hdr.width) // 2, _sc(22, scale)))
    d.rounded_rectangle((_sc(32, scale), _sc(64, scale), tw - _sc(32, scale), notch_y - _sc(24, scale)), radius=_sc(10, scale), fill=(44, 36, 72, 245), outline=(*COL_GOLD_LIGHT, 200), width=1)
    q1 = render_text_image([(quote[:15], FONT_WENKAI, _sc(tw_v * 0.044, scale), (*COL_INK_DARK, 245))], pad=2, fallbacks=FONT_FALLBACKS)
    q2 = render_text_image([(quote[15:], FONT_WENKAI, _sc(tw_v * 0.044, scale), (*COL_INK_DARK, 245))], pad=2, fallbacks=FONT_FALLBACKS)
    im.alpha_composite(q1, ((tw - q1.width) // 2, notch_y + _sc(22, scale)))
    im.alpha_composite(q2, ((tw - q2.width) // 2, notch_y + _sc(22, scale) + q1.height + _sc(6, scale)))
    sha = render_text_image([("SHA-256 · 9f4c2a1b...e831d04a", FONT_SERIF_LIGHT, _sc(tw_v * 0.032, scale), (*COL_INK_MUTED, 235))], pad=2, fallbacks=FONT_FALLBACKS)
    im.alpha_composite(sha, ((tw - sha.width) // 2, th - _sc(46, scale)))
    return glow_sprite(im, (90, 72, 48), max(1.0, 2.0 * scale), 0.0, shadow=True, shadow_radius=max(3.0, 12.0 * scale), shadow_strength=0.32)


def _build_vinyl_sprite(diam_v: float, title: str, scale: float) -> Sprite:
    s = _sc(diam_v, scale)
    cx = cy = s / 2.0
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    r_max = s * 0.48
    disc = np.zeros((s, s, 4), dtype=np.float32)
    in_d = r <= r_max
    grooves = 24.0 + (0.5 + 0.5 * np.sin(r * (1.8 / max(0.25, scale)))) * 16.0
    disc[in_d, 0] = grooves[in_d] * 1.10
    disc[in_d, 1] = grooves[in_d] * 0.96
    disc[in_d, 2] = grooves[in_d] * 0.80
    disc[..., 3] = np.clip((r_max - r) * 1.5, 0.0, 1.0) * 255.0
    r_lbl = r_max * 0.42
    disc[r <= r_lbl, :3] = np.array([246.0, 236.0, 216.0], np.float32)
    disc[r <= r_max * 0.055, :3] = np.array([58.0, 46.0, 34.0], np.float32)
    im = Image.fromarray(np.clip(disc, 0, 255).astype(np.uint8), "RGBA")
    lbl = render_text_image([(title, FONT_SERIF_LIGHT, _sc(diam_v * 0.075, scale), (*COL_INK_DARK, 235))], pad=1, fallbacks=FONT_FALLBACKS)
    im.alpha_composite(lbl, (int(cx - lbl.width / 2), int(cy - r_lbl * 0.58)))
    return to_sprite(im)


def _synth_demo_audio(wav_path: str, sr: int = 48000) -> str:
    n = int(round(TOTAL_DUR * sr))
    t = np.arange(n, dtype=np.float32) / float(sr)
    pad = (
        0.10 * np.sin(2.0 * np.pi * 261.63 * t)
        + 0.08 * np.sin(2.0 * np.pi * 329.63 * t + 0.5)
        + 0.07 * np.sin(2.0 * np.pi * 392.00 * t + 1.1)
    ) * (np.sin(np.pi * np.clip(t / TOTAL_DUR, 0.0, 1.0)) ** 0.35)
    out = np.stack([pad, pad], axis=1).astype(np.float32)

    def mix_at(sec: float, clip: np.ndarray) -> None:
        i0 = int(round(sec * sr))
        i1 = min(n, i0 + len(clip))
        if i1 > i0:
            out[i0:i1] += clip[: i1 - i0]

    mix_at(1.25, synth_celesta_bell(sr, freq=880.0, gain=0.22))
    mix_at(3.40, synth_card_flip_swish(sr, gain=0.22))
    mix_at(4.65, synth_celesta_bell(sr, freq=1046.5, gain=0.24))
    mix_at(4.83, synth_card_flip_swish(sr, gain=0.18))
    mix_at(7.55, synth_celesta_bell(sr, freq=1174.6, gain=0.25))
    write_wav_stereo(wav_path, normalize_peak(out, 0.92), sr=sr)
    return wav_path


def _worker_seg1(seg_out: str, cfg: dict[str, Any]) -> None:
    cv2.setNumThreads(1)
    w, h, fps, scale, aspect = cfg["w"], cfg["h"], cfg["fps"], cfg["scale"], cfg["aspect"]
    vw, vh, scx, scy = _layout(aspect)
    t0, t1 = SEG_BOUNDS["seg1_reveal"]
    f0, f1 = int(round(t0 * fps)), int(round(t1 * fps))
    c = cfg["text"]

    neb = _make_nebula_bg(w, h)
    parch = _make_parchment(w, h, 101)
    sub_dark = _text_spr(c["awaken_subtitle"], FONT_SERIF_LIGHT, 30.0 if aspect == "16:9" else 26.0, COL_GOLD_PALE, scale)
    brand = _text_spr(c["brand_title"], FONT_SERIF_LIGHT, 74.0 if aspect == "16:9" else 62.0, COL_GOLD_ANTIQUE, scale)
    head = _text_spr(c["hero_headline"], FONT_SERIF_LIGHT, 56.0 if aspect == "16:9" else 44.0, COL_INK_DARK, scale)
    badge = _text_spr(c["hero_badge"], FONT_WENKAI, 28.0 if aspect == "16:9" else 25.0, COL_INK_MID, scale)

    bf = ButterflyWingRig(tex_size=max(120, _sc(220, scale)))
    trk = ContinuousSplineTrack([
        SplineKeyframe(0.0, scx, scy - 30.0, 290.0, rest_heading=12.0, flap_hz=2.6, stop=True),
        SplineKeyframe(1.25, scx - (280.0 if aspect == "16:9" else 180.0), scy + 130.0, 185.0, rest_heading=48.0, flap_hz=3.3),
        SplineKeyframe(2.15, scx + (320.0 if aspect == "16:9" else 210.0), scy - 180.0, 142.0, rest_heading=38.0, flap_hz=3.1, stop=True),
        SplineKeyframe(2.50, scx + (460.0 if aspect == "16:9" else 310.0), scy - 165.0, 146.0, rest_heading=74.0, flap_hz=3.5),
        SplineKeyframe(t1, vw + 210.0, scy - 245.0, 154.0, rest_heading=78.0, flap_hz=3.9),
    ])

    proc = open_video_writer(seg_out, w, h, fps, crf=20 if cfg["draft"] else 16, preset="veryfast" if cfg["draft"] else "fast", gop=fps, encoder=cfg["encoder"])
    prog = SegmentProgress("seg1_reveal", f1 - f0)
    try:
        for i in range(f1 - f0):
            t = (f0 + i) / fps
            t_rev = 1.25
            dark_f = apply_camera_bg(neb, 1.12 - 0.12 * seg_progress(t, 0.0, t_rev), 0.0, 0.0, scale) if t < t_rev + 0.65 else None
            if dark_f is not None:
                add_radial_glow_roi(dark_f, scx, scy - 30.0, 88.0, COL_GOLD_LIGHT, 0.85, scale)
                blit_sprite(dark_f, sub_dark, scx, scy + 220.0, opacity=1.0 - seg_progress(t, t_rev - 0.25, t_rev + 0.1), scale=scale)
            if t < t_rev:
                frame = dark_f
            else:
                p_b = seg_progress(t, t_rev, t1)
                cz = 1.06 - 0.06 * ease_out(p_b)
                pf = apply_camera_bg(parch, cz, 0.0, 0.0, scale)
                pt = ease_out(seg_progress(t, t_rev + 0.15, t_rev + 0.75))
                cam_blit(pf, brand, scx, scy - 135.0, cz, 0.0, 0.0, scx, scy, opacity=pt, scale=scale)
                cam_blit(pf, head, scx, scy + 10.0, cz, 0.0, 0.0, scx, scy, opacity=pt, scale=scale)
                cam_blit(pf, badge, scx, scy + 125.0, cz, 0.0, 0.0, scx, scy, opacity=pt * 0.9, scale=scale)
                rev = ease_in_out(seg_progress(t, t_rev, t_rev + 0.62))
                frame = _blend_scroll_reveal(dark_f, pf, rev) if (rev < 0.999 and dark_f is not None) else pf
            if t_rev <= t <= t_rev + 0.55:
                bx, by, _ = trk.pos_at(t_rev)
                draw_touch_ripple_roi(frame, bx, by, seg_progress(t, t_rev, t_rev + 0.55), scale, max_r_v=165.0)
            bf.draw_track(frame, trk, t, scale, t_min=0.0)
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(i + 1)
    finally:
        close_video_writer(proc)


def _worker_seg2(seg_out: str, cfg: dict[str, Any]) -> None:
    cv2.setNumThreads(1)
    w, h, fps, scale, aspect = cfg["w"], cfg["h"], cfg["fps"], cfg["scale"], cfg["aspect"]
    vw, _vh, scx, scy = _layout(aspect)
    t0, t1 = SEG_BOUNDS["seg2_card_ticket"]
    f0, f1 = int(round(t0 * fps)), int(round(t1 * fps))
    c = cfg["text"]

    parch = _make_parchment(w, h, 202)
    cw_v, ch_v = (360.0, 530.0) if aspect == "16:9" else (440.0, 650.0)
    card_back, card_front = _build_procedural_card_pair(cw_v, ch_v, c["card_serial"], scale)
    ticket_spr = _build_ticket_sprite(430.0 if aspect == "16:9" else 510.0, 620.0 if aspect == "16:9" else 740.0, c["card_serial"], c["ticket_quote"], scale)
    hdr1 = _text_spr(c["card_header"], FONT_SERIF_LIGHT, 48.0 if aspect == "16:9" else 42.0, COL_INK_DARK, scale)
    hdr2 = _text_spr(c["ticket_header"], FONT_SERIF_LIGHT, 48.0 if aspect == "16:9" else 42.0, COL_INK_DARK, scale)
    hy = 108.0 if aspect == "16:9" else 290.0

    t_flip = 3.40
    t_tkt_tap = 4.65
    t_tkt_anim = t_tkt_tap + 0.18  # 因果延迟：先出涟漪，+0.18s 后再移卡出票根

    bf = ButterflyWingRig(tex_size=max(110, _sc(200, scale)))
    tap_x = (scx + 310.0) if aspect == "16:9" else (scx + 225.0)
    tap_y = (scy - 110.0) if aspect == "16:9" else (scy - 310.0)
    trk = ContinuousSplineTrack(
        [
            SplineKeyframe(t0, -180.0, scy - 120.0, 142.0, rest_heading=96.0, flap_hz=3.4),
            SplineKeyframe(t_flip, scx - 245.0, scy - 210.0, 126.0, rest_heading=26.0, flap_hz=3.2),
            SplineKeyframe(4.15, scx - 225.0, scy - 198.0, 124.0, rest_heading=78.0, flap_hz=3.0),
            SplineKeyframe(t_tkt_tap, tap_x, tap_y, 128.0, rest_heading=48.0, flap_hz=3.4),
            SplineKeyframe(5.55, tap_x + 85.0, tap_y - 115.0, 124.0, rest_heading=-52.0, flap_hz=2.9, stop=True),
            SplineKeyframe(6.08, scx + 60.0, tap_y - 88.0, 127.0, rest_heading=-82.0, flap_hz=3.4),
            SplineKeyframe(t1, -210.0, tap_y - 165.0, 134.0, rest_heading=-78.0, flap_hz=3.9),
        ],
        [HoverOscillation(3.50, 4.10, amp_x=14.0, amp_y=11.0)],
    )

    proc = open_video_writer(seg_out, w, h, fps, crf=20 if cfg["draft"] else 16, preset="veryfast" if cfg["draft"] else "fast", gop=fps, encoder=cfg["encoder"])
    prog = SegmentProgress("seg2_card_ticket", f1 - f0)
    try:
        for i in range(f1 - f0):
            t = (f0 + i) / fps
            if t < t_tkt_anim:
                z = 1.0 + 0.18 * math.sin(seg_progress(t, t_flip - 0.1, t_tkt_tap - 0.15) * math.pi)
                cz, cdx, cdy = cam_focus(z, scx, scy - 60.0, scx, scy)
            else:
                cz, cdx, cdy = 1.0, 0.0, 0.0
            frame = apply_camera_bg(parch, cz, cdx, cdy, scale)

            sw_h = ease_in_out(seg_progress(t, t_tkt_anim, t_tkt_anim + 0.30))
            if sw_h < 0.99:
                blit_sprite(frame, hdr1, scx, hy, opacity=1.0 - sw_h, scale=scale)
            if sw_h > 0.01:
                blit_sprite(frame, hdr2, scx, hy, opacity=sw_h, scale=scale)

            fp = ease_in_out(seg_progress(t, t_flip - 0.12, t_flip + 0.48))
            sp = ease_in_out(seg_progress(t, t_tkt_anim, t_tkt_anim + 0.58))
            card_x = (scx - 310.0 * sp) if aspect == "16:9" else scx
            card_op = 1.0 if aspect == "16:9" else (1.0 - sp)
            if card_op > 0.01:
                spr_c = warp_sprite_3d_y(card_back, fp * math.pi) if fp < 0.5 else warp_sprite_3d_y(card_front, (fp - 1.0) * math.pi)
                cam_blit(frame, spr_c, card_x, scy + 20.0, cz, cdx, cdy, scx, scy, opacity=card_op, scale=scale)
                if t_flip + 0.5 <= t <= t_flip + 1.4:
                    px_c, py_c, ez_c = cam_project(card_x, scy + 20.0, cz, cdx, cdy, scx, scy)
                    apply_diagonal_sheen_roi(frame, px_c, py_c, cw_v * ez_c, ch_v * ez_c, seg_progress(t, t_flip + 0.5, t_flip + 1.4), scale)

            if t >= t_tkt_anim:
                tp = ease_out(seg_progress(t, t_tkt_anim, t_tkt_anim + 0.62))
                tx = (scx + 285.0) if aspect == "16:9" else scx
                ty = (scy + 35.0) + (1.0 - tp) * 180.0
                cam_blit(frame, ticket_spr, tx, ty, cz, cdx, cdy, scx, scy, opacity=min(1.0, tp * 1.4), scale=scale)

            for ev in (t_flip, t_tkt_tap):
                if ev <= t <= ev + 0.55:
                    bx, by, _ = trk.pos_at(ev)
                    draw_touch_ripple_roi(frame, bx, by, seg_progress(t, ev, ev + 0.55), scale, max_r_v=148.0)
            bf.draw_track(frame, trk, t, scale, t_min=t0)
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(i + 1)
    finally:
        close_video_writer(proc)


def _worker_seg3(seg_out: str, cfg: dict[str, Any]) -> None:
    cv2.setNumThreads(1)
    w, h, fps, scale, aspect = cfg["w"], cfg["h"], cfg["fps"], cfg["scale"], cfg["aspect"]
    vw, _vh, scx, scy = _layout(aspect)
    t0, t1 = SEG_BOUNDS["seg3_vinyl"]
    f0, f1 = int(round(t0 * fps)), int(round(t1 * fps))
    c = cfg["text"]

    parch = _make_parchment(w, h, 303)
    hdr = _text_spr(c["vinyl_header"], FONT_SERIF_LIGHT, 48.0 if aspect == "16:9" else 42.0, COL_INK_DARK, scale)
    s_name = _text_spr(c["song_title"], FONT_SERIF_LIGHT, 52.0, COL_INK_DARK, scale)
    s_cred = _text_spr(c["song_credits"], FONT_WENKAI, 22.0 if aspect == "16:9" else 20.0, COL_INK_MID, scale)

    pw_v, ph_v = (1220.0, 410.0) if aspect == "16:9" else (790.0, 880.0)
    pw, ph = _sc(pw_v, scale), _sc(ph_v, scale)
    card_im = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ImageDraw.Draw(card_im).rounded_rectangle((1, 1, pw - 2, ph - 2), radius=_sc(24, scale), fill=(247, 238, 220, 248), outline=(*COL_GOLD_ANTIQUE, 185), width=max(1, _sc(2.0, scale)))
    card_bg = glow_sprite(card_im, (100, 80, 52), max(2.0, 4.0 * scale), 0.0, shadow=True, shadow_radius=max(3.0, 14.0 * scale), shadow_strength=0.26)

    vd = 305.0 if aspect == "16:9" else 360.0
    vcx = (scx - 390.0) if aspect == "16:9" else scx
    vcy = (scy + 35.0) if aspect == "16:9" else (scy - 155.0)
    vinyl = _build_vinyl_sprite(vd, c["song_title"], scale)

    t_vtap = 7.55  # 轻点前静止 (0° + ▶)，轻点后 C¹ 柔顺起转 + || + 唤醒频谱
    bf = ButterflyWingRig(tex_size=max(110, _sc(200, scale)))
    trk = ContinuousSplineTrack(
        [
            SplineKeyframe(t0, vw + 195.0, 240.0 if aspect == "16:9" else 470.0, 152.0, rest_heading=-106.0, flap_hz=3.4),
            SplineKeyframe(t_vtap, vcx + vd * 0.36, vcy - vd * 0.32, 134.0, rest_heading=-42.0, flap_hz=3.3),
            SplineKeyframe(8.55, (scx + 480.0) if aspect == "16:9" else (scx + 310.0), (scy - 210.0) if aspect == "16:9" else (scy - 385.0), 124.0, rest_heading=32.0, flap_hz=2.9, stop=True),
            SplineKeyframe(9.35, (scx + 620.0) if aspect == "16:9" else (scx + 395.0), (scy - 230.0) if aspect == "16:9" else (scy - 405.0), 128.0, rest_heading=74.0, flap_hz=3.4),
            SplineKeyframe(t1, vw + 220.0, (scy - 320.0) if aspect == "16:9" else (scy - 510.0), 134.0, rest_heading=78.0, flap_hz=3.9),
        ],
        [HoverOscillation(8.58, 9.28, amp_x=12.0, amp_y=10.0)],
    )

    proc = open_video_writer(seg_out, w, h, fps, crf=20 if cfg["draft"] else 16, preset="veryfast" if cfg["draft"] else "fast", gop=fps, encoder=cfg["encoder"])
    prog = SegmentProgress("seg3_vinyl", f1 - f0)
    try:
        for i in range(f1 - f0):
            t = (f0 + i) / fps
            dt_s = max(0.0, t - t_vtap)
            p_wake = float(smoothstep(min(1.0, dt_s / 0.35))) if t >= t_vtap else 0.0
            spin_deg = 0.0 if dt_s <= 0.0 else -52.0 * (dt_s - 0.48 * (1.0 - math.exp(-dt_s / 0.48)))
            rms_sim = (0.45 + 0.35 * math.sin(dt_s * 6.5)) * p_wake

            frame = apply_camera_bg(parch, 1.0, 0.0, 0.0, scale)

            # 古铜金 Alpha 混合高辨识度同心声波圆环（局部紧致 ROI）
            cx_px, cy_px = _sc(vcx, scale), _sc(vcy, scale)
            ring_col = np.array([142.0, 100.0, 42.0], dtype=np.float32)
            r_step = 88.0 if aspect == "16:9" else 102.0
            r_max = _sc(vd * 0.76 + 3 * r_step + 28.0, scale) + 12
            rx0, rx1 = max(0, cx_px - r_max), min(w, cx_px + r_max + 1)
            ry0, ry1 = max(0, cy_px - r_max), min(h, cy_px + r_max + 1)
            if rx1 > rx0 and ry1 > ry0:
                rmask = np.zeros((ry1 - ry0, rx1 - rx0), dtype=np.float32)
                for k, ba in enumerate((0.46, 0.38, 0.30, 0.22)):
                    rr = _sc(vd * 0.76 + k * r_step + rms_sim * 22.0, scale)
                    cv2.circle(rmask, (cx_px - rx0, cy_px - ry0), rr, float(ba * (0.76 + 0.24 * p_wake)), max(2, _sc(2.5, scale)), cv2.LINE_AA)
                m = np.clip(rmask, 0.0, 1.0)[..., None]
                roi = frame[ry0:ry1, rx0:rx1]
                roi += (ring_col[None, None, :] - roi) * m

            blit_sprite(frame, hdr, scx, 128.0 if aspect == "16:9" else 290.0, opacity=1.0, scale=scale)
            blit_sprite(frame, card_bg, scx, scy + 35.0 if aspect == "16:9" else scy + 55.0, opacity=1.0, scale=scale)

            rot_v = vinyl if abs(spin_deg) < 0.02 else rotate_sprite_rgba(vinyl, spin_deg)
            blit_sprite(frame, rot_v, vcx, vcy, opacity=1.0, scale=scale)

            if aspect == "16:9":
                blit_sprite(frame, s_name, scx + 60.0, scy - 45.0, opacity=1.0, scale=scale)
                blit_sprite(frame, s_cred, scx + 150.0, scy + 20.0, opacity=0.92, scale=scale)
                btn_x, btn_y, eq_cx, eq_y = scx - 75.0, scy + 125.0, scx + 230.0, scy + 142.0
            else:
                blit_sprite(frame, s_name, scx, scy + 105.0, opacity=1.0, scale=scale)
                blit_sprite(frame, s_cred, scx, scy + 172.0, opacity=0.92, scale=scale)
                btn_x, btn_y, eq_cx, eq_y = scx, scy + 265.0, scx, scy + 395.0

            bx_c, by_c, br = _sc(btn_x, scale), _sc(btn_y, scale), _sc(34.0, scale)
            cv2.circle(frame, (bx_c, by_c), br, tuple(float(x) for x in COL_CRIMSON), -1, cv2.LINE_AA)
            if t < t_vtap + 0.06:
                tr = max(5, _sc(13.5, scale))
                pts = np.array([[bx_c - int(tr * 0.5), by_c - int(tr * 0.85)], [bx_c - int(tr * 0.5), by_c + int(tr * 0.85)], [bx_c + int(tr * 0.92), by_c]], np.int32)
                cv2.fillConvexPoly(frame, pts, (250.0, 244.0, 232.0), cv2.LINE_AA)
            else:
                pw_b, ph_b, gp = max(2, _sc(5.5, scale)), max(6, _sc(20.0, scale)), max(2, _sc(5.5, scale))
                cv2.rectangle(frame, (bx_c - gp - pw_b, by_c - ph_b // 2), (bx_c - gp, by_c + ph_b // 2), (250.0, 244.0, 232.0), -1)
                cv2.rectangle(frame, (bx_c + gp, by_c - ph_b // 2), (bx_c + gp + pw_b, by_c + ph_b // 2), (250.0, 244.0, 232.0), -1)

            for b in range(12):
                wave = 0.5 + 0.5 * math.sin(dt_s * 7.5 + b * 0.65)
                lvl = 0.12 + 0.82 * wave * p_wake
                bh_px = max(3, _sc(48.0 * lvl, scale))
                ex = _sc(eq_cx - 110.0 + (b + 0.5) * (220.0 / 12.0), scale)
                ey = _sc(eq_y, scale)
                bw_p = max(3, _sc(10.0, scale))
                cv2.rectangle(frame, (ex - bw_p // 2, ey - bh_px), (ex + bw_p // 2, ey), tuple(float(x) for x in COL_GOLD_ANTIQUE), -1)

            if t_vtap <= t <= t_vtap + 0.58:
                bx, by, _ = trk.pos_at(t_vtap)
                draw_touch_ripple_roi(frame, bx, by, seg_progress(t, t_vtap, t_vtap + 0.58), scale, max_r_v=158.0)
            bf.draw_track(frame, trk, t, scale, t_min=t0)
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(i + 1)
    finally:
        close_video_writer(proc)


def main() -> None:
    ap = argparse.ArgumentParser(description="真 3D 飞蝶导览与因果涟漪 UI 交互合成模板（横竖双画幅）")
    ap.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9")
    ap.add_argument("--res", choices=["1080p", "4k"], default="1080p")
    ap.add_argument("--config", default="", help="自定义 JSON 配置文件路径")
    ap.add_argument("--init-config", default="", help="导出默认 JSON 配置模板后退出")
    ap.add_argument("-o", "--output", default="/tmp/butterfly_guided_ui_demo.mp4")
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
    wav_path = _synth_demo_audio(os.path.join(renderer.cache_dir, "demo_audio.wav"))

    w_cfg = {"w": prof.width, "h": prof.height, "fps": prof.fps, "scale": prof.scale, "aspect": args.aspect, "encoder": prof.encoder, "draft": prof.draft, "text": text_cfg}
    specs = [
        SegmentSpec("seg1_reveal", fingerprint={"v": 1, "c": w_cfg}, worker_fn=_worker_seg1, worker_args=(w_cfg,)),
        SegmentSpec("seg2_card_ticket", fingerprint={"v": 1, "c": w_cfg}, worker_fn=_worker_seg2, worker_args=(w_cfg,)),
        SegmentSpec("seg3_vinyl", fingerprint={"v": 1, "c": w_cfg}, worker_fn=_worker_seg3, worker_args=(w_cfg,)),
    ]
    renderer.run(
        specs,
        only_segments=parse_segments_arg(args.segments),
        force=args.force,
        workers=prof.workers,
        audio_path=wav_path,
        audio_duration=TOTAL_DUR,
    )


if __name__ == "__main__":
    main()
