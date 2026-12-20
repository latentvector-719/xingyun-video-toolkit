#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""暖调烛火化星尘 & 磨砂语音留言气泡一镜到底转场（通用脱敏模板）。

视觉三幕结构（总长 10s，支持 --draft 与多核增量缓存）：
  - seg1 (0.0–3.2s)：暖金烛火微光呼吸 → 轻风吹散化为漫天金粉星尘 + 过渡寄语
  - seg2 (3.2–7.6s)：深邃星夜中依次浮现 6 条磨砂玻璃语音留言气泡（带实时动态声波条与预览词句）
  - seg3 (7.6–10.0s)：全部气泡与星尘向中心汇流 → 绽放「▶ 正在播放」星海光环切入下一章

用法：
  # 1. 零素材直接试跑 2 核草稿预览
  .venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --draft --workers 2 -o /tmp/candle_demo.mp4

  # 2. 导出 JSON 配置自定义寄语与语音气泡文案
  .venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --init-config my_candle.json
  .venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --config my_candle.json -o candle_transition.mp4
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
    add_glow_points,
    add_incremental_args,
    blit_sprite,
    build_render_profile,
    close_video_writer,
    ease_out,
    glow_sprite,
    open_video_writer,
    parse_segments_arg,
    render_gradient_text,
    render_text_image,
    scale_sprite,
    seg_progress,
    smoothstep,
    to_sprite,
    write_wav_stereo,
)

VW, VH = 1920, 1080

DEFAULT_CONFIG: dict[str, Any] = {
    "quote_line1": "从写下的文字，到说出口的声音",
    "quote_line2": "每一句祝福，都在星海里回响",
    "play_label": "▶  正在播放 · 来自远方的声音",
    "bubbles": [
        {"sender": "同行者 A", "dur": "0:12\"", "text": "愿你新的一岁永远自由滚烫！"},
        {"sender": "同行者 B", "dur": "0:09\"", "text": "谢谢你的歌声陪我走过低谷"},
        {"sender": "同行者 C", "dur": "0:15\"", "text": "下一次现场，我们前排见！"},
        {"sender": "同行者 D", "dur": "0:11\"", "text": "平安顺遂，万事胜意"},
        {"sender": "同行者 E", "dur": "0:08\"", "text": "继续奔赴更辽阔的星辰大海"},
        {"sender": "同行者 F", "dur": "0:14\"", "text": "永远为你亮起这一片星海"},
    ],
}


def _night_bg(w: int, h: int, warm_k: float = 0.0) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.52) / (h * 0.52)
    rad = np.sqrt(nx * nx * 0.8 + ny * ny)
    v = np.clip(1.0 - rad * 0.85, 0.0, 1.0)
    bg = np.zeros((h, w, 3), dtype=np.float32)
    bg[..., 0] = 10.0 + 18.0 * v + 68.0 * warm_k * (v ** 1.8)
    bg[..., 1] = 11.0 + 14.0 * v + 34.0 * warm_k * (v ** 2.0)
    bg[..., 2] = 28.0 + 38.0 * v - 10.0 * warm_k * v
    return bg


def _make_bubble_sprite(sender: str, dur: str, text: str, scale: float) -> tuple[np.ndarray, np.ndarray]:
    bw, bh = 540, 118
    im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([2, 2, bw - 3, bh - 3], radius=24, fill=(32, 28, 62, 165), outline=(255, 220, 240, 115), width=2)
    # Small glowing play dot
    d.ellipse([22, 22, 56, 56], fill=(255, 168, 210, 230))
    d.polygon([(35, 31), (35, 47), (47, 39)], fill=(25, 20, 48, 255))
    s_img = render_text_image([(sender, FONT_BOLD, 24, (255, 234, 246, 255))], pad=2)
    d_img = render_text_image([(dur, FONT_REG, 20, (210, 198, 238, 230))], pad=2)
    t_img = render_text_image([(text, FONT_REG, 22, (240, 236, 252, 240))], pad=2)
    im.alpha_composite(s_img, (72, 20))
    im.alpha_composite(d_img, (bw - d_img.width - 24, 22))
    im.alpha_composite(t_img, (72, 66))
    return scale_sprite(to_sprite(im), scale)


def _synth_ambient_wav(out_wav: str, dur: float = 10.0, sr: int = 48000) -> str:
    n = int(round(dur * sr))
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
    # Gentle warm pad chord (C4-G4-B4-D5) + soft chime accents
    freqs = [261.63, 392.00, 493.88, 587.33]
    sig = np.zeros(n, dtype=np.float32)
    for i, f in enumerate(freqs):
        env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 0.7
        sig += 0.10 * env * np.sin(2.0 * np.pi * f * t + i * 0.7)
    # Soft bubble chimes in seg2
    for k, ct in enumerate([3.4, 4.0, 4.6, 5.2, 5.8, 6.4]):
        dt = t - ct
        m = (dt >= 0.0) & (dt < 0.7)
        if np.any(m):
            f = 660.0 + k * 75.0
            sig[m] += 0.12 * np.exp(-dt[m] * 7.0) * np.sin(2.0 * np.pi * f * dt[m])
    # Swell into play badge at 8.4s
    dt_s = t - 8.2
    ms = dt_s >= 0.0
    sig[ms] += 0.14 * np.exp(-dt_s[ms] * 2.2) * np.sin(2.0 * np.pi * 523.25 * dt_s[ms])
    fade_in = np.clip(t / 0.6, 0.0, 1.0)
    fade_out = np.clip((dur - t) / 0.8, 0.0, 1.0)
    sig = np.clip(sig * fade_in * fade_out * 0.85, -0.95, 0.95)
    stereo = np.stack([sig, sig], axis=1)
    write_wav_stereo(out_wav, stereo, sr=sr)
    return out_wav


def _worker_seg1(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    q1 = scale_sprite(glow_sprite(render_gradient_text(cfg["quote_line1"], FONT_FLOW, 66, (255, 246, 224), (255, 198, 164), pad=8), (255, 168, 110), 14, 0.85), S)
    q2 = scale_sprite(glow_sprite(render_gradient_text(cfg["quote_line2"], FONT_REG, 36, (245, 236, 255), (210, 196, 255), pad=6), (170, 140, 255), 10, 0.65), S)

    rng = np.random.default_rng(101)
    n_p = 150
    ang = rng.uniform(-math.pi * 0.85, -math.pi * 0.15, n_p)
    spd = rng.uniform(80, 440, n_p)
    vx = np.cos(ang) * spd + rng.uniform(-90, 120, n_p)
    vy = np.sin(ang) * spd
    br = rng.uniform(0.35, 1.0, n_p)

    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    for fi in range(f0, f1):
        t = fi / prof.fps
        blow = float(smoothstep(seg_progress(t, 1.1, 2.8)))
        frame = _night_bg(prof.width, prof.height, warm_k=1.0 - 0.85 * blow)

        # Warm candle flame core before blow
        flame_op = (1.0 - blow) * (0.85 + 0.15 * math.sin(t * 9.0))
        if flame_op > 0.01:
            fx = 960.0 + 6.0 * math.sin(t * 5.2)
            fy = 560.0 - 5.0 * math.cos(t * 6.5)
            add_glow_points(frame, [fx], [fy], [2.4 * flame_op], (255, 200, 115), glow_sigma=46.0, core=1.2, glow=1.35, scale=S)
            add_glow_points(frame, [fx], [fy - 18.0], [1.6 * flame_op], (255, 245, 215), glow_sigma=18.0, core=1.4, glow=0.9, scale=S)

        # Stardust dispersion after blow
        if t >= 1.0:
            bt = t - 1.0
            dec = 1.0 - math.exp(-bt * 1.15)
            px = 960.0 + vx * dec / 1.15
            py = 560.0 + vy * dec / 1.15
            fade = max(0.0, 1.0 - bt / 2.6)
            add_glow_points(frame, px, py, br * fade * 0.9, (255, 224, 165), glow_sigma=10.0, core=1.0, glow=0.75, scale=S)

        # Quote fade in/out
        op = float(smoothstep(seg_progress(t, 0.6, 1.4))) * (1.0 - float(smoothstep(seg_progress(t, 2.5, 3.2))))
        if op > 0.005:
            blit_sprite(frame, q1, 960, 440, op, scale=S)
            blit_sprite(frame, q2, 960, 535, op * 0.9, scale=S)

        proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        prog.update(fi - f0 + 1)
    close_video_writer(proc)


def _worker_seg2(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    bubbles = cfg.get("bubbles", DEFAULT_CONFIG["bubbles"])[:6]
    slots = [(440, 260), (1460, 290), (470, 540), (1430, 560), (450, 820), (1450, 830)]
    sprs = [_make_bubble_sprite(b["sender"], b["dur"], b["text"], S) for b in bubbles]

    rng = np.random.default_rng(202)
    sx, sy = rng.uniform(0, VW, 70), rng.uniform(0, VH, 70)
    sph = rng.uniform(0, 6.28, 70)

    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    for fi in range(f0, f1):
        t = fi / prof.fps
        frame = _night_bg(prof.width, prof.height, warm_k=0.12)
        si = 0.25 + 0.35 * np.sin(sph + t * 2.2) ** 2
        add_glow_points(frame, sx, sy, si, (215, 205, 255), glow_sigma=6.0, core=0.7, glow=0.45, scale=S)

        for i, spr in enumerate(sprs):
            ts = t0 + 0.15 + i * 0.55
            if t < ts:
                continue
            k = ease_out(seg_progress(t, ts, ts + 0.55))
            cx, cy = slots[i % len(slots)]
            bob = 5.0 * math.sin(t * 1.8 + i * 1.1)
            blit_sprite(frame, spr, cx, cy + bob + 28.0 * (1.0 - k), k, scale=S)

            # Animated mini waveform inside bubble
            for b in range(14):
                wx = (cx - 40 + b * 14) * S
                hh = (4.0 + 11.0 * (0.4 + 0.6 * abs(math.sin(t * 7.0 + b * 0.7 + i)))) * S
                wy = (cy + bob + 28.0 * (1.0 - k) - 18.0) * S
                x0, x1 = max(0, int(wx)), min(prof.width, int(wx + max(2, 5 * S)))
                y0, y1 = max(0, int(wy - hh)), min(prof.height, int(wy + hh))
                if x1 > x0 and y1 > y0:
                    dst = frame[y0:y1, x0:x1]
                    dst += (np.array([255, 192, 232], np.float32) - dst) * 0.85 * k

        proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        prog.update(fi - f0 + 1)
    close_video_writer(proc)


def _worker_seg3(out_path: str, t0: float, t1: float, prof, cfg: dict) -> None:
    S = prof.scale
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    bubbles = cfg.get("bubbles", DEFAULT_CONFIG["bubbles"])[:6]
    slots = [(440, 260), (1460, 290), (470, 540), (1430, 560), (450, 820), (1450, 830)]
    sprs = [_make_bubble_sprite(b["sender"], b["dur"], b["text"], S) for b in bubbles]

    play_img = render_gradient_text(cfg["play_label"], FONT_BOLD, 48, (255, 250, 255), (255, 198, 232), pad=10)
    play_spr = scale_sprite(glow_sprite(play_img, (255, 145, 215), 16, 0.9, shadow_radius=4.5, shadow_strength=0.8), S)

    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    for fi in range(f0, f1):
        t = fi / prof.fps
        conv = float(smoothstep(seg_progress(t, t0, t0 + 1.15)))
        frame = _night_bg(prof.width, prof.height, warm_k=0.12 * (1.0 - conv))

        # Bubbles swirl into center
        if conv < 0.99:
            for i, spr in enumerate(sprs):
                cx0, cy0 = slots[i % len(slots)]
                cx = cx0 + (960.0 - cx0) * conv
                cy = cy0 + (540.0 - cy0) * conv + math.sin(conv * math.pi) * (65.0 if i % 2 == 0 else -65.0)
                sc = max(0.08, 1.0 - 0.85 * conv)
                op = 1.0 - float(smoothstep(seg_progress(conv, 0.65, 1.0)))
                if op > 0.01:
                    blit_sprite(frame, scale_sprite(spr, sc), cx, cy, op, scale=S)

        # Starlight convergence burst + play label
        bt = t - (t0 + 0.95)
        if bt >= 0.0:
            flash = math.exp(-bt * 3.0) * 2.2
            add_glow_points(frame, [960.0], [540.0], [flash], (255, 224, 245), glow_sigma=62.0, core=0.3, glow=1.2, scale=S)
            pk = ease_out(seg_progress(bt, 0.0, 0.65))
            fade_end = 1.0 - float(smoothstep(seg_progress(t, t1 - 0.45, t1)))
            blit_sprite(frame, scale_sprite(play_spr, 0.88 + 0.12 * pk), 960.0, 540.0, pk * fade_end, scale=S)

        proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        prog.update(fi - f0 + 1)
    close_video_writer(proc)


def main() -> None:
    ap = argparse.ArgumentParser(description="暖调烛火化星尘 & 磨砂语音气泡转场模板")
    ap.add_argument("--init-config", default="", help="导出默认 JSON 配置模板并退出")
    ap.add_argument("--config", default="", help="自定义 JSON 配置文件路径")
    ap.add_argument("--audio", default="", help="可选外部 BGM 音频（不传则自动合成温柔氛围音效）")
    ap.add_argument("--width", type=int, default=VW)
    ap.add_argument("--height", type=int, default=VH)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("-o", "--output", default="candle_starlight_transition.mp4")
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
    audio_path = args.audio if (args.audio and os.path.isfile(args.audio)) else _synth_ambient_wav(os.path.join(renderer.cache_dir, "ambient.wav"), dur=10.0)

    prof_fp = {"w": prof.width, "h": prof.height, "fps": prof.fps, "enc": prof.encoder, "draft": prof.draft}
    specs = [
        SegmentSpec(name="seg1", fingerprint={"p": prof_fp, "q": [cfg["quote_line1"], cfg["quote_line2"]], "v": 1}, worker_fn=_worker_seg1, worker_args=(0.0, 3.2, prof, cfg)),
        SegmentSpec(name="seg2", fingerprint={"p": prof_fp, "b": cfg["bubbles"], "v": 1}, worker_fn=_worker_seg2, worker_args=(3.2, 7.6, prof, cfg)),
        SegmentSpec(name="seg3", fingerprint={"p": prof_fp, "b": cfg["bubbles"], "pl": cfg["play_label"], "v": 1}, worker_fn=_worker_seg3, worker_args=(7.6, 10.0, prof, cfg)),
    ]
    renderer.run(specs, only_segments=parse_segments_arg(args.segments), force=args.force, workers=prof.workers, audio_path=audio_path, audio_duration=10.0)


if __name__ == "__main__":
    main()
