#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""星雲小工坊 Video-as-Code 最小可运行示例：星空流光艺术字（零外部素材依赖）。

演示能力：
  - tools/lib/incremental.py 分段增量渲染 + 多核并行 + 全环境每核进度看板
  - tools/lib/fonts.py 跨平台字体自动映射 + 渐变艺术字渲染
  - tools/lib/compositing.py 缓动曲线 + 发光 Sprite + 星尘粒子合成
  - tools/lib/media.py 径向暗角遮罩

用法：
  .venv/bin/python examples/demo_starlight_credits.py --draft --workers 2
  .venv/bin/python examples/demo_starlight_credits.py --workers 4 -o /tmp/demo_starlight.mp4
"""
from __future__ import annotations

import argparse
import math
import os
import sys

import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(os.path.dirname(_THIS_DIR), "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from lib import (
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
    make_vignette,
    open_video_writer,
    parse_segments_arg,
    render_gradient_text,
    render_text_image,
    seg_progress,
    smoothstep,
    to_sprite,
)


def _render_card(
    out_path: str,
    title: str,
    subtitle: str,
    width: int,
    height: int,
    fps: int,
    duration: float,
    encoder: str,
    draft: bool,
    seed: int,
) -> None:
    scale = width / 1920.0
    n_frames = max(1, int(round(duration * fps)))
    rng = np.random.default_rng(seed)

    # 预渲染深海星夜底图与径向暗角
    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    bg = np.zeros((height, width, 3), dtype=np.float32)
    bg += (1.0 - yy) * np.array([10.0, 16.0, 36.0], np.float32) + yy * np.array([22.0, 14.0, 42.0], np.float32)
    bg *= make_vignette(width, height, strength=0.45)

    # 静态背景星点与漂浮星尘参数
    n_stars = 70
    sx = rng.uniform(0.05 * width, 0.95 * width, n_stars).astype(np.float32)
    sy = rng.uniform(0.08 * height, 0.92 * height, n_stars).astype(np.float32)
    sph = rng.uniform(0.0, 6.28, n_stars).astype(np.float32)
    sbr = rng.uniform(0.35, 0.95, n_stars).astype(np.float32)

    # 预渲染发光渐变主标题与副标题 Sprite
    title_img = render_gradient_text(
        title, FONT_FLOW, max(28, int(round(92 * scale))),
        top_rgb=(255, 248, 224), bot_rgb=(255, 186, 128), pad=12,
    )
    title_spr = glow_sprite(title_img, (255, 198, 120), radius=max(4.0, 12.0 * scale), strength=0.75)

    sub_img = render_text_image([(subtitle, FONT_REG, max(16, int(round(36 * scale))), (215, 230, 255, 240))], pad=8)
    sub_spr = glow_sprite(sub_img, (130, 195, 255), radius=max(3.0, 7.0 * scale), strength=0.55)

    proc = open_video_writer(
        out_path, width, height, fps,
        crf=20 if draft else 16,
        preset="veryfast" if draft else "medium",
        gop=fps,
        encoder=encoder,
    )
    prog = SegmentProgress(out_path, n_frames)
    try:
        for fi in range(n_frames):
            t = fi / float(fps)
            frame = bg.copy()
            twinkle = sbr * (0.65 + 0.35 * np.sin(t * 2.4 + sph))
            cur_y = (sy - t * 14.0 * scale) % height
            add_glow_points(frame, sx, cur_y, twinkle, (195, 220, 255), glow_sigma=max(2.0, 5.0 * scale), core=0.7, glow=0.8)

            fade_in = smoothstep(seg_progress(t, 0.25, 1.05))
            fade_out = 1.0 - smoothstep(seg_progress(t, duration - 0.85, duration - 0.05))
            op = float(fade_in * fade_out)
            if op > 0.005:
                dy = 24.0 * scale * (1.0 - ease_out(seg_progress(t, 0.25, 1.15)))
                blit_sprite(frame, title_spr, width * 0.5, height * 0.44 + dy, op)
                sub_op = op * float(smoothstep(seg_progress(t, 0.65, 1.35)))
                if sub_op > 0.005:
                    blit_sprite(frame, sub_spr, width * 0.5, height * 0.58 + dy * 0.6, sub_op)

            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi + 1)
    finally:
        close_video_writer(proc)


def main() -> None:
    ap = argparse.ArgumentParser(description="Video-as-Code 最小可运行星空艺术字示例")
    ap.add_argument("-o", "--output", default="/tmp/xingyun_demo_starlight.mp4", help="输出视频路径")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=30)
    add_incremental_args(ap)
    a = ap.parse_args()

    prof = build_render_profile(a, width=a.width, height=a.height, fps=a.fps)
    cards = [
        ("seg1_open", "星海启程", "Video-as-Code · Multi-Core Incremental Render", 3.0, 101),
        ("seg2_end", "愿继续远航", "XingYun Video Toolkit · Open Source", 3.0, 202),
    ]
    specs = [
        SegmentSpec(
            name=name,
            fingerprint={"w": prof.width, "h": prof.height, "fps": prof.fps, "title": t, "sub": s},
            worker_fn=_render_card,
            worker_args=(t, s, prof.width, prof.height, prof.fps, dur, prof.encoder, prof.draft, seed),
        )
        for name, t, s, dur, seed in cards
    ]
    renderer = IncrementalRenderer(a.output, cache_dir=a.cache_dir or None)
    renderer.run(specs, only_segments=parse_segments_arg(a.segments), force=a.force, workers=prof.workers)


if __name__ == "__main__":
    main()
