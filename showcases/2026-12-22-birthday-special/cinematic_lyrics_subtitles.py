#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""影视级场景化歌词字幕动效引擎（多情绪配色 + 音频能量联动 + 流光扫光 + 竖排/横排排版）。

核心特性（示例 9s 三主题连播，支持 JSON 自定义歌词与主题）：
  - 主题 1（0.0–3.0s）：星海蓝紫横排 + 单向平滑漂移 + 流光扫光高光
  - 主题 2（3.0–6.0s）：暖金琥珀横排 + 音频能量脉冲发光 + 柔和投影
  - 主题 3（6.0–9.0s）：诗意右侧竖排排版（Vertical Layout）+ 逐列渐显

用法：
  # 1. 零外部素材直接试跑 3 核草稿版
  .venv/bin/python showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py --draft --workers 3 -o /tmp/lyrics_demo.mp4

  # 2. 导出 JSON 配置自定义歌词时间轴与主题风格
  .venv/bin/python showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py --init-config my_lyrics.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any

import numpy as np
from PIL import Image

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(_THIS_DIR)), "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from lib import (
    FONT_BRUSH,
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
    write_wav_stereo,
)

VW, VH = 1920, 1080

DEFAULT_CONFIG: dict[str, Any] = {
    "lines": [
        {
            "t0": 0.0,
            "t1": 3.0,
            "layout": "horizontal",
            "theme": "starlight",
            "text": "穿过漫长黑夜，终会遇见满天星光",
            "sub": "THROUGH THE NIGHT INTO THE STARLIGHT",
        },
        {
            "t0": 3.0,
            "t1": 6.0,
            "layout": "horizontal",
            "theme": "warm_gold",
            "text": "把所有炽热与热爱，都写进这一首诗",
            "sub": "EVERY SPARK BECOMES A SONG",
        },
        {
            "t0": 6.0,
            "t1": 9.0,
            "layout": "vertical",
            "theme": "rose_mist",
            "text": "山海自有归期",
            "sub": "风雨自有相逢",
        },
    ]
}

THEMES = {
    "starlight": {"top": (244, 250, 255), "bot": (165, 208, 255), "glow": (110, 175, 255), "bg": (14, 22, 52)},
    "warm_gold": {"top": (255, 250, 228), "bot": (255, 198, 132), "glow": (255, 168, 95), "bg": (38, 22, 16)},
    "rose_mist": {"top": (255, 245, 250), "bot": (255, 182, 218), "glow": (240, 125, 195), "bg": (34, 16, 40)},
}


def _render_vertical_column(text: str, font_path: str, size: int, top_rgb, bot_rgb) -> Image.Image:
    chars = [render_gradient_text(ch, font_path, size, top_rgb, bot_rgb, pad=4) for ch in text]
    w = max(c.width for c in chars)
    step = int(size * 1.12)
    h = step * len(chars) + 24
    col = Image.new("RGBA", (w + 16, h), (0, 0, 0, 0))
    for i, c in enumerate(chars):
        col.alpha_composite(c, ((col.width - c.width) // 2, 8 + i * step))
    return col


def _synth_melody_wav(out_wav: str, dur: float = 9.0, sr: int = 48000) -> str:
    n = int(round(dur * sr))
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
    notes = [(0.0, 293.66), (1.5, 329.63), (3.0, 392.00), (4.5, 440.00), (6.0, 523.25), (7.5, 493.88)]
    sig = np.zeros(n, dtype=np.float32)
    for nt, f in notes:
        dt = t - nt
        m = (dt >= 0.0) & (dt < 2.2)
        sig[m] += 0.16 * np.exp(-dt[m] * 1.4) * np.sin(2.0 * np.pi * f * dt[m])
    sig *= np.clip(t / 0.3, 0.0, 1.0) * np.clip((dur - t) / 0.6, 0.0, 1.0)
    write_wav_stereo(out_wav, np.stack([sig, sig], axis=1), sr=sr)
    return out_wav


def _worker_line(out_path: str, item: dict, prof) -> None:
    S = prof.scale
    t0, t1 = float(item["t0"]), float(item["t1"])
    f0, f1 = int(round(t0 * prof.fps)), int(round(t1 * prof.fps))
    th = THEMES.get(item.get("theme", "starlight"), THEMES["starlight"])
    is_vert = item.get("layout") == "vertical"

    if is_vert:
        c1 = _render_vertical_column(item["text"], FONT_BRUSH, 72, th["top"], th["bot"])
        c2 = _render_vertical_column(item.get("sub", ""), FONT_FLOW, 56, th["top"], th["bot"])
        s1 = scale_sprite(glow_sprite(c1, th["glow"], 14, 0.85, shadow_radius=4.5, shadow_strength=0.8), S)
        s2 = scale_sprite(glow_sprite(c2, th["glow"], 12, 0.72, shadow_radius=4.0, shadow_strength=0.75), S)
    else:
        m_img = render_gradient_text(item["text"], FONT_FLOW, 74, th["top"], th["bot"], pad=10)
        s_img = render_text_image([(item.get("sub", ""), FONT_REG, 24, (230, 224, 248, 220))], pad=4)
        s1 = scale_sprite(glow_sprite(m_img, th["glow"], 14, 0.88, shadow_radius=5.0, shadow_strength=0.82), S)
        s2 = scale_sprite(glow_sprite(s_img, th["glow"], 8, 0.55), S)

    yy, xx = np.mgrid[0:prof.height, 0:prof.width].astype(np.float32)
    rad = np.sqrt(((xx - prof.width * 0.5) / (prof.width * 0.5)) ** 2 * 0.8 + ((yy - prof.height * 0.5) / (prof.height * 0.5)) ** 2)
    v = np.clip(1.0 - rad * 0.78, 0.0, 1.0)
    base_bg = np.zeros((prof.height, prof.width, 3), dtype=np.float32)
    for c in range(3):
        base_bg[..., c] = 6.0 + th["bg"][c] * (0.4 + 1.15 * v)

    rng = np.random.default_rng(int(t0 * 10) + 17)
    px = rng.uniform(0, VW, 55)
    py = rng.uniform(0, VH, 55)
    pph = rng.uniform(0, 6.28, 55)

    proc = open_video_writer(out_path, prof.width, prof.height, prof.fps, crf=18 if not prof.draft else 23, preset="faster" if prof.draft else "medium", gop=prof.fps, encoder=prof.encoder)
    prog = SegmentProgress(out_path, f1 - f0)
    dur = max(0.1, t1 - t0)
    for fi in range(f0, f1):
        t = fi / prof.fps
        u = (t - t0) / dur
        frame = base_bg.copy()
        energy = 0.55 + 0.45 * math.sin(t * 4.5) ** 2
        add_glow_points(frame, (px + 18.0 * (t - t0)) % VW, py, (0.25 + 0.35 * np.sin(pph + t * 2.4) ** 2) * energy, th["glow"], glow_sigma=8.0, core=0.8, glow=0.6, scale=S)

        op = float(smoothstep(seg_progress(u, 0.0, 0.22))) * (1.0 - float(smoothstep(seg_progress(u, 0.78, 1.0))))
        if is_vert:
            op2 = float(smoothstep(seg_progress(u, 0.16, 0.38))) * (1.0 - float(smoothstep(seg_progress(u, 0.78, 1.0))))
            blit_sprite(frame, s1, 1460, 540 - 12 * u, op, scale=S)
            blit_sprite(frame, s2, 1340, 560 - 12 * u, op2, scale=S)
        else:
            # Directional sweep-light shimmer across main lyric sprite
            rgb, a = s1
            cols = np.linspace(0.0, 1.0, a.shape[1], dtype=np.float32)
            sweep = np.exp(-((cols - (u * 1.4 - 0.2)) / 0.12) ** 2) * 85.0 * energy
            rgb_s = np.clip(rgb + sweep[None, :, None], 0.0, 255.0)
            drift_x = (u - 0.5) * 34.0
            blit_sprite(frame, (rgb_s, a), 960 + drift_x, 515, op, scale=S)
            blit_sprite(frame, s2, 960 + drift_x * 0.7, 605, op * 0.88, scale=S)

        proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
        prog.update(fi - f0 + 1)
    close_video_writer(proc)


def main() -> None:
    ap = argparse.ArgumentParser(description="影视级场景化歌词字幕动效引擎（多主题 + 流光扫光 + 竖排/横排）")
    ap.add_argument("--init-config", default="", help="导出默认 JSON 配置模板并退出")
    ap.add_argument("--config", default="", help="自定义 JSON 配置文件路径")
    ap.add_argument("--audio", default="", help="可选外部音频（不传则自动合成轻柔旋律）")
    ap.add_argument("--width", type=int, default=VW)
    ap.add_argument("--height", type=int, default=VH)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("-o", "--output", default="cinematic_lyrics_subtitles.mp4")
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

    lines = cfg.get("lines", DEFAULT_CONFIG["lines"])
    total_dur = max(float(it["t1"]) for it in lines)
    renderer = IncrementalRenderer(out, cache_dir=args.cache_dir or None, cache_tag=f"{os.path.splitext(os.path.basename(out))[0]}_{prof.encoder}")
    audio_path = args.audio if (args.audio and os.path.isfile(args.audio)) else _synth_melody_wav(os.path.join(renderer.cache_dir, "melody.wav"), dur=total_dur)

    prof_fp = {"w": prof.width, "h": prof.height, "fps": prof.fps, "enc": prof.encoder, "draft": prof.draft}
    specs = [SegmentSpec(name=f"line{i+1}", fingerprint={"p": prof_fp, "it": it, "v": 1}, worker_fn=_worker_line, worker_args=(it, prof)) for i, it in enumerate(lines)]
    renderer.run(specs, only_segments=parse_segments_arg(args.segments), force=args.force, workers=prof.workers, audio_path=audio_path, audio_duration=total_dur)


if __name__ == "__main__":
    main()
