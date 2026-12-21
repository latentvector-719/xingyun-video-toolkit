#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2.39:1 宽银幕节拍硬切与三联屏预告片框架（时变低通滤波开场 + 70 BPM 节拍网格 + 三分屏 + 变形宽银幕水平眩光）。

视觉与音频结构（12s 浓缩示范版，支持通过 JSON 自定义章节与落版文案）：
  - seg1 (0.0–3.5s)：2.39:1 遮幅（Letterbox）+ 时变低通滤波闷音铺底 + 变形宽银幕水平眩光（Anamorphic Flare）+ 节拍硬切
  - seg2 (3.5–7.5s)：70 BPM 节拍加速硬切 + 三分屏（Triptych）同步推进 + 上扫渐强音（Riser Sweep）
  - seg3 (7.5–12.0s)：黑场骤停蓄力 → Drop 低频下潜脉冲 + 压轴主标题与定档字卡

用法：
  # 1. 无外部素材直接试跑（内置程序化舞台光效 + 70 BPM 合成节拍与滤波扫频音效）
  .venv/bin/python showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py --draft --workers 3 -o /tmp/trailer_demo.mp4

  # 2. 导出配置自定义片名、章节标题与定档文案
  .venv/bin/python showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py --init-config my_trailer.json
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

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(_THIS_DIR)), "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from lib import (
    FONT_BOLD,
    FONT_BRUSH,
    FONT_REG,
    IncrementalRenderer,
    SegmentProgress,
    SegmentSpec,
    add_glow_points,
    add_incremental_args,
    blit_sprite,
    build_render_profile,
    close_video_writer,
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
    synth_riser,
    synth_sub_pulse,
    time_varying_lowpass,
    write_wav_stereo,
)

VW, VH = 1920, 1080

DEFAULT_CONFIG: dict[str, Any] = {
    "part1_tag": "PART 01 · THE SPARK",
    "part1_title": "当第一束光穿透夜幕",
    "part2_tag": "PART 02 · THE JOURNEY",
    "part2_title": "跨越山海的双向奔赴",
    "finale_title": "星 海 远 航",
    "finale_sub": "2026 · 特别企划正片即将上线",
    "studio_credit": "出品：星雲小工坊",
}


def _procedural_stage(w: int, h: int, t: float, mode: int = 0) -> np.ndarray:
    """生成电影感舞台光柱/星海程序化底图（零外部素材演示用）。"""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    palettes = [
        ((28, 42, 95), (165, 78, 190)),
        ((22, 65, 110), (240, 125, 155)),
        ((45, 25, 85), (255, 185, 110)),
    ]
    c1, c2 = palettes[mode % len(palettes)]
    beam = np.exp(-((nx - 0.35 * math.sin(t * 1.4 + mode)) * 2.2 + ny * 0.4) ** 2 * 3.5)
    beam2 = np.exp(-((nx + 0.35 * math.cos(t * 1.1 + mode)) * 2.0 - ny * 0.3) ** 2 * 4.0)
    rad = np.clip(1.0 - np.sqrt(nx * nx * 0.7 + ny * ny) * 0.85, 0.0, 1.0)
    bg = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        bg[..., ch] = 8.0 + c1[ch] * rad + c2[ch] * (0.45 * beam + 0.35 * beam2)
    return bg


def _apply_letterbox(frame: np.ndarray, ratio: float = 0.115) -> None:
    h = frame.shape[0]
    bar = int(round(h * ratio))
    if bar > 0:
        frame[:bar, :] = 0.0
        frame[h - bar :, :] = 0.0


def _anamorphic_flare(frame: np.ndarray, cy_v: float, strength: float, color, scale: float) -> None:
    if strength <= 0.01:
        return
    h, w = frame.shape[:2]
    cy = int(round(cy_v * scale))
    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = (np.arange(w, dtype=np.float32)[None, :] - w * 0.5) / (w * 0.5)
    band = np.exp(-((yy - cy) / max(2.0, 14.0 * scale)) ** 2) * np.exp(-(xx * xx) * 2.2)
    frame += band[..., None] * np.array(color, dtype=np.float32) * strength


def _synth_trailer_wav(out_wav: str, dur: float = 12.0, sr: int = 48000) -> str:
    n = int(round(dur * sr))
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
    # 低频铺底 + 70 BPM 节拍脉冲 + 开场低通滤波渐开 + 8.2s Drop 下潜重音
    sig = 0.14 * np.sin(2.0 * np.pi * 55.0 * t) * (0.6 + 0.4 * np.clip(t / 7.5, 0.0, 1.0))
    sig += 0.06 * np.sin(2.0 * np.pi * 165.0 * t) * np.clip(t / 3.5, 0.0, 1.0)
    beat = 60.0 / 70.0
    for k in range(1, 9):
        bt = k * beat
        if bt < 7.4:
            dt = t - bt
            m = (dt >= 0.0) & (dt < 0.35)
            sig[m] += 0.24 * np.exp(-dt[m] * 14.0) * np.sin(2.0 * np.pi * (95.0 - 45.0 * dt[m]) * dt[m])

    mix = np.stack([sig, sig], axis=1).astype(np.float32)
    # 前 3.5s 施加 260Hz -> 14kHz 时变低通滤波（开场闷音渐开）
    intro_n = min(n, int(round(3.5 * sr)))
    u_in = np.linspace(0.0, 1.0, intro_n, dtype=np.float32)
    mix[:intro_n] = time_varying_lowpass(mix[:intro_n], 260.0 * ((14000.0 / 260.0) ** (u_in ** 1.8)), sr=sr)

    # 6.0s..8.1s 频谱上扫渐强音（Riser Sweep）
    riser = synth_riser(sr=sr, duration=2.1, f_start=95.0, f_end=480.0, gain=0.14)
    r0 = int(round(6.0 * sr))
    r1 = min(n, r0 + len(riser))
    mix[r0:r1] += riser[: r1 - r0]

    # 8.2s Drop 低频下潜脉冲 + 泛音和弦
    boom = synth_sub_pulse(sr=sr, duration=2.4, f_start=72.0, f_end=28.0, gain=0.38)
    b0 = int(round(8.2 * sr))
    b1 = min(n, b0 + len(boom))
    mix[b0:b1] += boom[: b1 - b0]
    dt_d = t - 8.2
    md = (dt_d >= 0.0) & (dt_d < 3.0)
    chord = 0.13 * np.exp(-dt_d[md] * 1.2) * np.sin(2.0 * np.pi * 329.63 * dt_d[md])
    mix[md, 0] += chord
    mix[md, 1] += chord

    env = (np.clip(t / 0.4, 0.0, 1.0) * np.clip((dur - t) / 0.7, 0.0, 1.0))[:, None]
    write_wav_stereo(out_wav, normalize_peak(mix * env, 0.94), sr=sr)
    return out_wav


def _worker_seg1(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    tag_spr = scale_sprite(glow_sprite(render_text_image([(cfg["part1_tag"], FONT_REG, 28, (185, 220, 255, 255))], pad=4), (110, 170, 255), 8, 0.7), S)
    ttl_spr = scale_sprite(glow_sprite(render_gradient_text(cfg["part1_title"], FONT_BOLD, 68, (255, 252, 255), (205, 224, 255), pad=8), (120, 175, 255), 14, 0.85, shadow_radius=5.0, shadow_strength=0.8), S)

    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    for fi in range(f0, f1):
        t = fi / prof.fps
        cut_id = int(t / (60.0 / 70.0)) % 3
        frame = _procedural_stage(prof.width, prof.height, t, mode=cut_id)
        flash = math.exp(-((t % (60.0 / 70.0)) * 12.0)) * 0.45
        _anamorphic_flare(frame, 540.0, 0.45 + flash, (120, 195, 255), S)
        op = float(smoothstep(seg_progress(t, 0.35, 0.95))) * (1.0 - float(smoothstep(seg_progress(t, t1 - 0.5, t1))))
        if op > 0.01:
            blit_sprite(frame, tag_spr, 960, 465, op, scale=S)
            blit_sprite(frame, ttl_spr, 960, 555, op, scale=S)
        _apply_letterbox(frame)
        proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        prog.update(fi - f0 + 1)
    close_video_writer(proc)


def _worker_seg2(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    tag_spr = scale_sprite(glow_sprite(render_text_image([(cfg["part2_tag"], FONT_REG, 28, (255, 210, 232, 255))], pad=4), (255, 130, 195), 8, 0.7), S)
    ttl_spr = scale_sprite(glow_sprite(render_gradient_text(cfg["part2_title"], FONT_BOLD, 68, (255, 250, 248), (255, 196, 224), pad=8), (255, 125, 195), 14, 0.88, shadow_radius=5.0, shadow_strength=0.82), S)

    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    pw = prof.width // 3
    gap = max(2, int(round(6 * S)))
    for fi in range(f0, f1):
        t = fi / prof.fps
        frame = np.zeros((prof.height, prof.width, 3), dtype=np.float32)
        # 3-panel synchronized triptych
        for k in range(3):
            panel = _procedural_stage(pw, prof.height, t * 1.25 + k * 0.7, mode=k)
            x0 = k * pw + (gap if k > 0 else 0)
            x1 = min(prof.width, (k + 1) * pw - (gap if k < 2 else 0))
            if x1 > x0:
                frame[:, x0:x1] = panel[:, : x1 - x0]
        _anamorphic_flare(frame, 540.0, 0.55, (255, 145, 215), S)
        op = float(smoothstep(seg_progress(t, t0 + 0.35, t0 + 0.9))) * (1.0 - float(smoothstep(seg_progress(t, t1 - 0.5, t1))))
        if op > 0.01:
            blit_sprite(frame, tag_spr, 960, 465, op, scale=S)
            blit_sprite(frame, ttl_spr, 960, 555, op, scale=S)
        _apply_letterbox(frame)
        proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        prog.update(fi - f0 + 1)
    close_video_writer(proc)


def _worker_seg3(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    title_spr = scale_sprite(glow_sprite(render_gradient_text(cfg["finale_title"], FONT_BRUSH, 128, (255, 250, 224), (255, 185, 205), pad=12), (255, 165, 140), 20, 0.95, shadow_radius=6.0, shadow_strength=0.85), S)
    sub_spr = scale_sprite(glow_sprite(render_text_image([(cfg["finale_sub"], FONT_REG, 36, (240, 232, 255, 255))], pad=6), (180, 145, 255), 10, 0.7), S)
    cred_spr = scale_sprite(glow_sprite(render_text_image([(cfg["studio_credit"], FONT_REG, 26, (225, 212, 240, 235))], pad=4), (255, 160, 210), 6, 0.5), S)

    drop_t = t0 + 0.70
    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    for fi in range(f0, f1):
        t = fi / prof.fps
        if t < drop_t:
            frame = np.zeros((prof.height, prof.width, 3), dtype=np.float32)
            pk = seg_progress(t, t0, drop_t)
            add_glow_points(frame, [960.0], [540.0], [pk * pk * 2.5], (255, 225, 245), glow_sigma=36.0, core=0.6, glow=1.2, scale=S)
        else:
            bt = t - drop_t
            frame = _procedural_stage(prof.width, prof.height, t, mode=2)
            _anamorphic_flare(frame, 490.0, 0.85 * math.exp(-bt * 1.2) + 0.25, (255, 205, 165), S)
            fade_out = 1.0 - float(smoothstep(seg_progress(t, t1 - 0.7, t1)))
            k1 = ease_out(seg_progress(bt, 0.0, 0.65))
            blit_sprite(frame, scale_sprite(title_spr, 1.16 - 0.16 * k1), 960, 480, k1 * fade_out, scale=S)
            k2 = ease_out(seg_progress(bt, 0.45, 1.1))
            blit_sprite(frame, sub_spr, 960, 610, k2 * fade_out, scale=S)
            k3 = ease_out(seg_progress(bt, 0.85, 1.4))
            blit_sprite(frame, cred_spr, 960, 860, k3 * fade_out, scale=S)
            if fade_out < 1.0:
                frame *= fade_out
        _apply_letterbox(frame)
        proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        prog.update(fi - f0 + 1)
    close_video_writer(proc)


def main() -> None:
    ap = argparse.ArgumentParser(description="2.39:1 宽银幕节拍硬切与三联屏预告片框架（脱敏示范模板）")
    ap.add_argument("--init-config", default="", help="导出默认 JSON 配置模板并退出")
    ap.add_argument("--config", default="", help="自定义 JSON 配置文件路径")
    ap.add_argument("--audio", default="", help="可选外部 BGM 音频（不传则自动合成悬念节拍音效）")
    ap.add_argument("--width", type=int, default=VW)
    ap.add_argument("--height", type=int, default=VH)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("-o", "--output", default="cinematic_trailer_framework.mp4")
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

    renderer = IncrementalRenderer(out, cache_dir=args.cache_dir or None, cache_tag=f"{os.path.splitext(os.path.basename(out))[0]}_{prof.encoder}")
    audio_path = args.audio if (args.audio and os.path.isfile(args.audio)) else _synth_trailer_wav(os.path.join(renderer.cache_dir, "trailer.wav"), dur=12.0)

    prof_fp = {"w": prof.width, "h": prof.height, "fps": prof.fps, "enc": prof.encoder, "draft": prof.draft}
    specs = [
        SegmentSpec(name="seg1", fingerprint={"p": prof_fp, "c": [cfg["part1_tag"], cfg["part1_title"]], "v": 1}, worker_fn=_worker_seg1, worker_args=(0.0, 3.5, prof, cfg)),
        SegmentSpec(name="seg2", fingerprint={"p": prof_fp, "c": [cfg["part2_tag"], cfg["part2_title"]], "v": 1}, worker_fn=_worker_seg2, worker_args=(3.5, 7.5, prof, cfg)),
        SegmentSpec(name="seg3", fingerprint={"p": prof_fp, "c": [cfg["finale_title"], cfg["finale_sub"], cfg["studio_credit"]], "v": 1}, worker_fn=_worker_seg3, worker_args=(7.5, 12.0, prof, cfg)),
    ]
    renderer.run(specs, only_segments=parse_segments_arg(args.segments), force=args.force, workers=prof.workers, audio_path=audio_path, audio_duration=12.0)


if __name__ == "__main__":
    main()
