#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""16:9 全画幅单曲先导预告片合成模板（柔边暗角 + 细线画框 + 光晕叠化 + 时变低通滤波入歌 + 混响留白）。

视觉与音频结构（12.5s 参数化示范版，支持通过 JSON 自定义文案与排期）：
  - seg1_intro (0.0–4.0s)：超椭圆柔边暗角 + 细线星芒画框 + 飘浮暖色散景光斑 + 开场片头与下三分之一叙事字幕
  - seg2_chorus (4.0–8.5s)：光晕叠化（Light-Bloom Cross-Dissolve）衔接时变低通滤波扫频入歌 + 书法歌词擦除扫光 + 黑场骤停（Blackout Pause）
  - seg3_outro (8.5–12.5s)：卷积混响尾音衔接尾奏 + 柔焦底图与居中定档信息排版

用法：
  # 1. 无外部素材试跑草稿（内置程序化暖调底图 + 时变低通滤波与卷积混响合成音轨）
  .venv/bin/python showcases/2026-12-22-birthday-special/single_teaser_music_film.py --draft --workers 3 -o /tmp/single_teaser_demo.mp4

  # 2. 导出 JSON 配置模板，自定义曲名、歌词、上线时间与分发平台
  .venv/bin/python showcases/2026-12-22-birthday-special/single_teaser_music_film.py --init-config my_single_teaser.json
  .venv/bin/python showcases/2026-12-22-birthday-special/single_teaser_music_film.py --config my_single_teaser.json --audio master.wav -o my_single_teaser.mp4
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

from lib import (
    FONT_BOLD,
    FONT_FLOW,
    FONT_REG,
    IncrementalRenderer,
    SegmentProgress,
    SegmentSpec,
    add_incremental_args,
    blit_sprite,
    build_render_profile,
    close_video_writer,
    convolve_hall_reverb,
    ease_out,
    glow_sprite,
    normalize_peak,
    open_video_writer,
    parse_segments_arg,
    render_gradient_text,
    render_text_image,
    scale_sprite,
    seg_progress,
    smoothstep,
    synth_sub_pulse,
    time_varying_lowpass,
    write_wav_stereo,
)

VW, VH = 1920, 1080

DEFAULT_CONFIG: dict[str, Any] = {
    "studio_header": "星 雲 小 工 坊   出 品",
    "open_sub": "原创应援单曲  ·  先导预告",
    "hook_line": "正片启航之前 · 歌声先行抵达",
    "hook_sub": "ORIGINAL SINGLE · TEASER PREVIEW",
    "lyric_1": "当 夜 幕 亮 起 远 方 的 星 辰",
    "lyric_2": "所 有 回 响 汇 成 温 暖 的 浪 潮",
    "end_eyebrow": "原创应援单曲 · 先导预告",
    "end_title": "《星 海 序 曲》",
    "release_date": "2026年12月22日 00:00",
    "platforms": "主流音乐平台  同步上线",
    "studio_footer": "出品：星雲小工坊",
}


def _build_frame_assets(w: int, h: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """构建超椭圆柔边暗角遮罩与 16:9 细线星芒画框（BGR + Alpha）。"""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = np.abs(xx - w * 0.5) / max(1.0, w * 0.5)
    ny = np.abs(yy - h * 0.5) / max(1.0, h * 0.5)
    d = (nx ** 3.2 + ny ** 3.2) ** (1.0 / 3.2)
    vig = np.clip(1.0 - 0.56 * np.clip((d - 0.58) / 0.48, 0.0, 1.0) ** 1.7, 0.30, 1.0)[:, :, None]

    s = w / float(VW)
    mx = max(12, int(round(66 * s)))
    my = max(10, int(round(52 * s)))
    gap = max(8, int(round(26 * s)))
    cx = w // 2
    lw = max(1, int(round(1.5 * s)))

    frame_img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(frame_img)
    col_line = (255, 214, 224, 82)
    col_star = (255, 234, 220, 185)
    pad = max(6, int(round(24 * s)))

    draw.line([(mx + pad, my), (cx - gap, my)], fill=col_line, width=lw)
    draw.line([(cx + gap, my), (w - mx - pad, my)], fill=col_line, width=lw)
    draw.line([(mx + pad, h - my), (cx - gap, h - my)], fill=col_line, width=lw)
    draw.line([(cx + gap, h - my), (w - mx - pad, h - my)], fill=col_line, width=lw)
    draw.line([(mx, my + pad), (mx, h - my - pad)], fill=col_line, width=lw)
    draw.line([(w - mx, my + pad), (w - mx, h - my - pad)], fill=col_line, width=lw)

    r_out = max(3, int(round(8 * s)))
    r_in = max(1, int(round(2 * s)))
    for sy in (my, h - my):
        pts = [
            (cx, sy - r_out), (cx + r_in, sy - r_in), (cx + r_out + r_in, sy),
            (cx + r_in, sy + r_in), (cx, sy + r_out), (cx - r_in, sy + r_in),
            (cx - r_out - r_in, sy), (cx - r_in, sy - r_in),
        ]
        draw.polygon(pts, fill=col_star)

    arr = np.array(frame_img)
    frame_bgr = arr[..., :3][..., ::-1].astype(np.float32)
    frame_alpha = (arr[..., 3:4].astype(np.float32)) / 255.0
    return vig, frame_bgr, frame_alpha


def _procedural_warm_backdrop(w: int, h: int, t: float, mode: int = 0) -> np.ndarray:
    """生成暖调舞台光晕程序化底图（无外部视频素材时用于演示）。"""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / max(1.0, w * 0.5)
    ny = (yy - h * 0.5) / max(1.0, h * 0.5)

    palettes = [
        ((34, 24, 58), (112, 86, 178)),   # BGR: deep plum + rose-champagne
        ((46, 36, 86), (138, 128, 218)),  # BGR: warm sunset rose
        ((58, 34, 62), (110, 148, 224)),  # BGR: amber-rose outro
    ]
    c_base, c_hi = palettes[mode % len(palettes)]
    orb1 = np.exp(-((nx - 0.32 * math.sin(t * 0.65 + mode)) ** 2 * 2.4 + (ny + 0.15) ** 2 * 3.0))
    orb2 = np.exp(-((nx + 0.36 * math.cos(t * 0.52 + mode)) ** 2 * 2.8 + (ny - 0.18) ** 2 * 3.2))
    rad = np.clip(1.0 - np.sqrt(nx * nx * 0.65 + ny * ny * 0.8) * 0.85, 0.0, 1.0)

    bg = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        bg[..., ch] = 10.0 + c_base[ch] * rad + c_hi[ch] * (0.48 * orb1 + 0.36 * orb2)
    return bg


def _apply_bokeh(frame: np.ndarray, t: float, strength: float, seed: int = 1220) -> None:
    """叠加漂浮暖玫瑰香槟色散景微粒（Bokeh Drift）。"""
    if strength <= 0.02:
        return
    h, w = frame.shape[:2]
    hw, hh = max(1, w // 2), max(1, h // 2)
    rng = np.random.default_rng(seed)
    count = 36
    x0 = rng.uniform(0.04, 0.96, count) * w
    y0 = rng.uniform(0.05, 0.95, count) * h
    vy = rng.uniform(14.0, 34.0, count) * (h / float(VH))
    vx = rng.uniform(-8.0, 8.0, count) * (w / float(VW))
    rad = rng.uniform(2.0, 7.0, count) * (w / float(VW))
    ph = rng.uniform(0.0, 6.28, count)
    amp = rng.uniform(0.25, 0.72, count)

    layer = np.zeros((hh, hw, 3), dtype=np.float32)
    for xi, yi, vxi, vyi, ri, phi, ai in zip(x0, y0, vx, vy, rad, ph, amp):
        px = ((xi + vxi * t + 10.0 * math.sin(t * 0.8 + phi)) % w) * 0.5
        py = ((yi - vyi * t) % h) * 0.5
        tw = ai * (0.45 + 0.55 * math.sin(t * 2.1 + phi)) * strength
        cv2.circle(layer, (int(px), int(py)), max(1, int(round(ri * 0.5))), (175 * tw, 195 * tw, 255 * tw), -1, cv2.LINE_AA)
    blur = cv2.GaussianBlur(layer, (0, 0), max(1.0, 2.2 * (w / float(VW))))
    frame += cv2.resize(blur, (w, h), interpolation=cv2.INTER_LINEAR)


def _apply_bloom(frame: np.ndarray, strength: float = 0.28) -> None:
    """暖色高光溢出（Highlight Bloom）。"""
    if strength <= 0.01:
        return
    h, w = frame.shape[:2]
    small = cv2.resize(np.clip(frame, 0, 255).astype(np.uint8), (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA).astype(np.float32)
    bright = np.clip(small - 145.0, 0.0, 255.0) * 1.35
    bright = cv2.GaussianBlur(bright, (0, 0), 7)
    frame += cv2.resize(bright, (w, h), interpolation=cv2.INTER_LINEAR) * strength


def _synth_single_teaser_wav(out_wav: str, dur: float = 12.5, sr: int = 48000) -> str:
    """合成三段式演示音轨：前奏铺垫 -> 2.0s 时变低通滤波扫频入副歌 -> 骤停卷积混响尾音 -> 尾奏和弦。"""
    n = int(round(dur * sr))
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
    mix = np.zeros((n, 2), dtype=np.float32)

    # 1. Act I: 柔和前奏垫音 (0.0 .. 4.2s)
    intro_n = int(round(4.2 * sr))
    ti = t[:intro_n]
    pad = (
        0.10 * np.sin(2.0 * np.pi * 220.0 * ti)
        + 0.08 * np.sin(2.0 * np.pi * 277.18 * ti)
        + 0.07 * np.sin(2.0 * np.pi * 329.63 * ti)
    )
    pad *= np.clip(ti / 0.6, 0.0, 1.0) * np.clip((4.2 - ti) / 1.4, 0.0, 1.0)
    mix[:intro_n] += np.stack([pad, pad], axis=1)

    # 2. Act II: 时变低通滤波扫频推门进入副歌 (2.4 .. 8.05s)
    c_start, c_end = 2.4, 8.05
    c0, c1 = int(round(c_start * sr)), int(round(c_end * sr))
    tc = np.arange(c1 - c0, dtype=np.float32) / float(sr)
    chorus_mono = (
        0.16 * np.sin(2.0 * np.pi * 220.0 * tc)
        + 0.13 * np.sin(2.0 * np.pi * 329.63 * tc)
        + 0.11 * np.sin(2.0 * np.pi * 440.0 * tc)
        + 0.09 * np.sin(2.0 * np.pi * 554.37 * tc)
        + 0.05 * np.sin(2.0 * np.pi * 880.0 * tc) * (0.5 + 0.5 * np.sin(2.0 * np.pi * 2.0 * tc))
    )
    chorus_st = np.stack([chorus_mono, chorus_mono * 0.96], axis=1).astype(np.float32)

    # 前 1.8s 施加 280Hz -> 18kHz 指数时变低通滤波扫频
    sweep_n = min(len(chorus_st), int(round(1.8 * sr)))
    u_sw = np.linspace(0.0, 1.0, sweep_n, dtype=np.float32)
    fc_curve = 280.0 * ((18000.0 / 280.0) ** (u_sw ** 2.1))
    chorus_st[:sweep_n] = time_varying_lowpass(chorus_st[:sweep_n], fc_curve, sr=sr, poles=2)
    chorus_st[:sweep_n] *= (0.5 * (1.0 - np.cos(np.pi * u_sw)))[:, None]
    # 末尾 50ms 骤停收口
    rel_n = min(len(chorus_st), int(round(0.05 * sr)))
    chorus_st[-rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32)[:, None]
    mix[c0:c1] += chorus_st

    # 3. 骤停卷积混响尾音（Convolution Reverb Tail）
    tail_slice = chorus_st[-int(round(0.75 * sr)) :]
    rev = convolve_hall_reverb(tail_slice, sr=sr, decay=1.6, ir_duration=3.2, wet_gain=0.028)
    r0 = int(round((c_end - 0.35) * sr))
    r1 = min(n, r0 + len(rev))
    mix[r0:r1] += rev[: r1 - r0]

    # 4. Act III: 尾奏钢琴感泛音和弦 (8.5 .. 12.5s)
    p0 = int(round(8.5 * sr))
    tp = np.arange(n - p0, dtype=np.float32) / float(sr)
    outro = (
        0.12 * np.sin(2.0 * np.pi * 261.63 * tp)
        + 0.09 * np.sin(2.0 * np.pi * 329.63 * tp)
        + 0.08 * np.sin(2.0 * np.pi * 392.00 * tp)
    ) * np.exp(-tp * 0.45) * np.clip(tp / 0.5, 0.0, 1.0) * np.clip((4.0 - tp) / 1.0, 0.0, 1.0)
    mix[p0:] += np.stack([outro, outro], axis=1)

    # 5. 低频音高下潜脉冲点缀
    for t_hit, g in ((0.15, 0.20), (4.00, 0.32), (8.05, 0.30)):
        hit = synth_sub_pulse(sr=sr, duration=1.6, gain=g)
        i0 = int(round(t_hit * sr))
        i1 = min(n, i0 + len(hit))
        if 0 <= i0 < n:
            mix[i0:i1] += hit[: i1 - i0]

    write_wav_stereo(out_wav, normalize_peak(mix, 0.94), sr=sr)
    return out_wav


def _blit_wipe(frame: np.ndarray, spr, cx_v: float, cy_v: float, opacity: float, wipe_p: float, scale: float) -> None:
    """带水平柔边擦除与微幅上浮的 Sprite 合成。"""
    if opacity <= 0.01:
        return
    rgb, alpha = spr
    # 转为 BGR 以匹配 OpenCV 帧通道顺序
    bgr = rgb[..., ::-1]
    sh, sw = bgr.shape[:2]
    if wipe_p < 0.999:
        xs = np.linspace(0.0, 1.0, sw, dtype=np.float32)[None, :, None]
        edge = 0.28
        mask = np.clip((wipe_p * (1.0 + edge) - xs) / edge, 0.0, 1.0)
        alpha = alpha * mask
    dy_v = 10.0 * (1.0 - wipe_p)
    blit_sprite(frame, (bgr, alpha), cx_v, cy_v + dy_v, opacity, scale=scale)


def _worker_seg1(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    vig, frame_bgr, frame_al = _build_frame_assets(prof.width, prof.height)

    open_h = scale_sprite(glow_sprite(render_text_image([(cfg["studio_header"], FONT_BOLD, 56, (255, 246, 238, 255))], pad=6), (165, 82, 118), 14, 0.78, shadow_radius=4.0, shadow_strength=0.72), S)
    open_s = scale_sprite(glow_sprite(render_text_image([(cfg["open_sub"], FONT_BOLD, 34, (255, 224, 236, 252))], pad=4), (165, 82, 118), 10, 0.65, shadow_radius=3.5, shadow_strength=0.68), S)
    hook_m = scale_sprite(glow_sprite(render_text_image([(cfg["hook_line"], FONT_FLOW, 70, (255, 248, 242, 255))], pad=8), (185, 88, 126), 14, 0.80, shadow_radius=4.5, shadow_strength=0.75), S)
    hook_s = scale_sprite(glow_sprite(render_text_image([(cfg["hook_sub"], FONT_REG, 24, (252, 228, 238, 238))], pad=4), (150, 72, 108), 8, 0.55), S)

    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    try:
        for fi in range(f0, f1):
            t = fi / prof.fps
            frame = _procedural_warm_backdrop(prof.width, prof.height, t, mode=0)
            frame *= vig
            _apply_bloom(frame, 0.24)
            _apply_bokeh(frame, t, 0.70 if t < 2.2 else 0.45)

            # 开场字卡 (0.25 .. 2.0s)
            if 0.25 <= t < 2.05:
                op = float(smoothstep(seg_progress(t, 0.25, 0.65))) * (1.0 - float(smoothstep(seg_progress(t, 1.65, 2.05))))
                wp = ease_out(seg_progress(t, 0.25, 1.05))
                _blit_wipe(frame, open_h, 960, 490, op, wp, S)
                _blit_wipe(frame, open_s, 960, 575, op, wp, S)

            # 下三分之一叙事钩子 (2.05 .. 3.95s)
            if 2.05 <= t < 3.98:
                op = float(smoothstep(seg_progress(t, 2.05, 2.45))) * (1.0 - float(smoothstep(seg_progress(t, 3.60, 3.98))))
                wp = ease_out(seg_progress(t, 2.05, 2.85))
                _blit_wipe(frame, hook_m, 960, 825, op, wp, S)
                _blit_wipe(frame, hook_s, 960, 905, op, wp, S)

            # 末尾光晕叠化预热 (3.65 .. 4.0s)
            if t >= 3.65:
                u = seg_progress(t, 3.65, 4.0)
                frame += np.array([[[28.0, 36.0, 56.0]]], np.float32) * (u * u * 0.45)

            frame = frame * (1.0 - frame_al) + frame_bgr * frame_al
            if t < 0.5:
                frame *= float(smoothstep(t / 0.5))
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi - f0 + 1)
    finally:
        close_video_writer(proc)


def _worker_seg2(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    vig, frame_bgr, frame_al = _build_frame_assets(prof.width, prof.height)

    lyr1 = scale_sprite(glow_sprite(render_text_image([(cfg["lyric_1"], FONT_FLOW, 82, (255, 248, 244, 255))], pad=10), (205, 86, 134), 18, 0.88, shadow_radius=5.0, shadow_strength=0.78), S)
    lyr2 = scale_sprite(glow_sprite(render_text_image([(cfg["lyric_2"], FONT_FLOW, 82, (255, 246, 250, 255))], pad=10), (225, 92, 148), 18, 0.90, shadow_radius=5.0, shadow_strength=0.78), S)

    cutoff_t = 8.05
    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    try:
        for fi in range(f0, f1):
            t = fi / prof.fps
            if t >= cutoff_t:
                # 骤停黑场留白（Blackout Pause），保留混响尾音听觉空间
                frame = np.zeros((prof.height, prof.width, 3), dtype=np.float32)
            else:
                frame = _procedural_warm_backdrop(prof.width, prof.height, t * 1.15, mode=1)
                frame *= vig
                # 副歌入场光晕叠化衰减
                if t < t0 + 0.45:
                    bell = (1.0 - seg_progress(t, t0, t0 + 0.45)) ** 1.6
                    frame += np.array([[[34.0, 44.0, 68.0]]], np.float32) * bell * 0.65
                _apply_bloom(frame, 0.34)
                _apply_bokeh(frame, t, 0.62)

                if t0 + 0.08 <= t < 6.02:
                    op = float(smoothstep(seg_progress(t, t0 + 0.08, t0 + 0.38))) * (1.0 - float(smoothstep(seg_progress(t, 5.72, 6.02))))
                    wp = ease_out(seg_progress(t, t0 + 0.08, t0 + 0.95))
                    _blit_wipe(frame, lyr1, 960, 845, op, wp, S)
                elif 6.05 <= t < cutoff_t:
                    op = float(smoothstep(seg_progress(t, 6.05, 6.35))) * (1.0 - float(smoothstep(seg_progress(t, cutoff_t - 0.16, cutoff_t))))
                    wp = ease_out(seg_progress(t, 6.05, 6.90))
                    _blit_wipe(frame, lyr2, 960, 845, op, wp, S)

                frame = frame * (1.0 - frame_al) + frame_bgr * frame_al
                if t > cutoff_t - 0.15:
                    frame *= 1.0 - seg_progress(t, cutoff_t - 0.15, cutoff_t)

            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi - f0 + 1)
    finally:
        close_video_writer(proc)


def _worker_seg3(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    vig, frame_bgr, frame_al = _build_frame_assets(prof.width, prof.height)

    eyebrow = scale_sprite(glow_sprite(render_text_image([(cfg["end_eyebrow"], FONT_BOLD, 34, (255, 224, 236, 250))], pad=4), (165, 78, 118), 10, 0.65), S)
    title = scale_sprite(glow_sprite(render_gradient_text(cfg["end_title"], FONT_FLOW, 168, (255, 250, 246), (255, 198, 224), pad=14), (210, 90, 140), 20, 0.92, shadow_radius=6.0, shadow_strength=0.82), S)
    r_date = scale_sprite(glow_sprite(render_text_image([(cfg["release_date"], FONT_BOLD, 46, (255, 238, 212, 255))], pad=6), (185, 110, 96), 12, 0.72), S)
    plats = scale_sprite(glow_sprite(render_text_image([(cfg["platforms"], FONT_BOLD, 36, (255, 234, 244, 252))], pad=4), (160, 82, 118), 10, 0.65), S)
    footer = scale_sprite(glow_sprite(render_text_image([(cfg["studio_footer"], FONT_BOLD, 40, (255, 242, 236, 252))], pad=4), (150, 72, 108), 10, 0.60), S)

    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    try:
        for fi in range(f0, f1):
            t = fi / prof.fps
            frame = _procedural_warm_backdrop(prof.width, prof.height, t * 0.6, mode=2) * 0.72
            frame *= vig
            _apply_bokeh(frame, t, 0.80)

            fade_in = float(smoothstep(seg_progress(t, t0, t0 + 0.65)))
            fade_out = 1.0 - float(smoothstep(seg_progress(t, t1 - 0.85, t1)))
            env = fade_in * fade_out

            k1 = ease_out(seg_progress(t, t0 + 0.10, t0 + 0.85))
            k2 = ease_out(seg_progress(t, t0 + 0.45, t0 + 1.25))
            _blit_wipe(frame, eyebrow, 960, 175, env * k1, k1, S)
            _blit_wipe(frame, title, 960, 350, env * k1, k1, S)
            _blit_wipe(frame, r_date, 960, 560, env * k2, k2, S)
            _blit_wipe(frame, plats, 960, 645, env * k2, k2, S)
            _blit_wipe(frame, footer, 960, 875, env * k2, k2, S)

            frame = frame * (1.0 - frame_al) + frame_bgr * frame_al
            frame *= env
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi - f0 + 1)
    finally:
        close_video_writer(proc)


def main() -> None:
    ap = argparse.ArgumentParser(description="16:9 全画幅单曲先导预告片合成模板（参数化脱敏版）")
    ap.add_argument("--init-config", default="", help="导出默认 JSON 配置模板并退出")
    ap.add_argument("--config", default="", help="自定义 JSON 配置文件路径")
    ap.add_argument("--audio", default="", help="可选外部立体声音频（不传则自动合成滤波扫频与混响演示音轨）")
    ap.add_argument("--width", type=int, default=VW)
    ap.add_argument("--height", type=int, default=VH)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("-o", "--output", default="single_teaser_music_film.mp4")
    add_incremental_args(ap)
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

    prof = build_render_profile(args, width=args.width, height=args.height, fps=args.fps)
    prof.scale = prof.width / float(VW)
    out = args.output
    if prof.draft and not out.endswith("_draft.mp4"):
        base, ext = os.path.splitext(out)
        out = f"{base}_draft{ext}"

    renderer = IncrementalRenderer(
        out,
        cache_dir=args.cache_dir or None,
        cache_tag=f"{os.path.splitext(os.path.basename(out))[0]}_{prof.encoder}",
    )
    audio_path = (
        args.audio
        if (args.audio and os.path.isfile(args.audio))
        else _synth_single_teaser_wav(os.path.join(renderer.cache_dir, "single_teaser.wav"), dur=12.5)
    )

    prof_fp = {"w": prof.width, "h": prof.height, "fps": prof.fps, "enc": prof.encoder, "draft": prof.draft}
    specs = [
        SegmentSpec(
            name="seg1_intro",
            fingerprint={"p": prof_fp, "c": [cfg["studio_header"], cfg["open_sub"], cfg["hook_line"], cfg["hook_sub"]], "v": 1},
            worker_fn=_worker_seg1,
            worker_args=(0.0, 4.0, prof, cfg),
        ),
        SegmentSpec(
            name="seg2_chorus",
            fingerprint={"p": prof_fp, "c": [cfg["lyric_1"], cfg["lyric_2"]], "v": 1},
            worker_fn=_worker_seg2,
            worker_args=(4.0, 8.5, prof, cfg),
        ),
        SegmentSpec(
            name="seg3_outro",
            fingerprint={"p": prof_fp, "c": [cfg["end_eyebrow"], cfg["end_title"], cfg["release_date"], cfg["platforms"], cfg["studio_footer"]], "v": 1},
            worker_fn=_worker_seg3,
            worker_args=(8.5, 12.5, prof, cfg),
        ),
    ]
    renderer.run(
        specs,
        only_segments=parse_segments_arg(args.segments),
        force=args.force,
        workers=prof.workers,
        audio_path=audio_path,
        audio_duration=12.5,
    )


if __name__ == "__main__":
    main()
