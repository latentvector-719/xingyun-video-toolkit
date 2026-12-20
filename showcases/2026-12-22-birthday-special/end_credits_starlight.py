#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""星海五段式片尾报幕通用模板（支持 JSON 配置、封面墙背景、多核增量与每核进度条）。

核心视觉结构（5 段独立缓存，支持 --segments 局部重渲）：
  - seg1: 开场致谢献词渐显
  - seg2: 宽平顶高亮慢速滚动主创名单（按分组排版，中心焦点区清晰高亮）
  - seg3: 发光渐变艺术书法字星海（可配祝福词/致谢词，浮现并向中心星尘旋聚）
  - seg4: 星光凝聚压轴主寄语
  - seg5: 厂牌徽章（可选 Logo 图片）与落版 Slogan

用法：
  # 1. 零外部素材直接试跑 2 核草稿版（~2 秒出片）
  .venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --draft --workers 2 -o /tmp/credits_demo.mp4

  # 2. 导出一份 JSON 配置文件并按需修改你的名单、标题与文案
  .venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --init-config my_credits.json

  # 3. 使用自定义配置 + 可选背景音乐 / 封面墙图片目录 / Logo 渲染正式 1080p 或 4K60fps
  .venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --config my_credits.json --audio bgm.wav --bg-covers covers/ --logo logo.png -o credits.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any

import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(_THIS_DIR)), "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from lib import (
    CoverWallBackground,
    FONT_BOLD,
    FONT_FLOW,
    FONT_KAI,
    FONT_REG,
    FONT_THIN,
    IncrementalRenderer,
    SegmentProgress,
    SegmentSpec,
    add_glow_points,
    add_incremental_args,
    blit_sprite,
    build_render_profile,
    close_video_writer,
    covers_dir_fingerprint,
    ease_in_out,
    ease_out,
    file_fingerprint,
    glow_sprite,
    load_logo_sprite,
    make_vignette,
    open_video_writer,
    parse_segments_arg,
    render_gradient_text,
    render_text_image,
    scale_sprite,
    seg_progress,
    smoothstep,
    to_sprite,
)

DEFAULT_CONFIG: dict[str, Any] = {
    "opening_kicker": "A FILM BY XINGYUN STUDIO",
    "opening_title": "致每一位同行的创作者",
    "opening_sub": "感谢这一路上的热爱、光亮与陪伴",
    "credits_groups": [
        {"role": "总策划 · 统筹", "names": ["策划 A", "策划 B"]},
        {"role": "剪辑 · 视觉特效", "names": ["剪辑师 A", "特效师 B", "调色师 C"]},
        {"role": "文案 · 字幕设计", "names": ["文案 A", "字幕设计 B"]},
        {"role": "音乐 · 混音制作", "names": ["编曲 A", "混音师 B"]},
        {"role": "特别鸣谢", "names": ["所有参与支持的朋友们"]},
    ],
    "wish_words": [
        "星河长明", "一路生花", "永远热爱", "闪闪发光",
        "继续远航", "平安顺遂", "心想事成", "奔赴山海",
        "未来可期", "满怀星光", "不忘初心", "向光而行",
    ],
    "finale_line1": "谨以此片，献给所有热爱创作的人",
    "finale_line2": "愿我们永远保持滚烫与自由",
    "studio_name": "星雲小工坊 · 出品",
    "outro_slogan": "愿星海长明 · 继续远航",
    "durations": {
        "seg1": 4.5,
        "seg2": 14.0,
        "seg3": 8.0,
        "seg4": 5.0,
        "seg5": 5.0,
    },
}

_PALETTES = [
    ((255, 250, 232), (255, 196, 128), (255, 198, 120)),  # 暖金
    ((235, 246, 255), (146, 206, 255), (120, 192, 255)),  # 星海蓝
    ((255, 238, 248), (242, 168, 224), (240, 155, 215)),  # 暖粉紫
    ((240, 255, 246), (156, 235, 205), (130, 220, 185)),  # 极光青
]


def _make_backdrop(w: int, h: int, bg_covers_dir: str | None, seed: int) -> tuple[np.ndarray, CoverWallBackground | None]:
    if bg_covers_dir and os.path.isdir(bg_covers_dir):
        wall = CoverWallBackground(bg_covers_dir, w, h)
        return np.zeros((h, w, 3), dtype=np.float32), wall
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    bg = (1.0 - yy) * np.array([9.0, 14.0, 32.0], np.float32) + yy * np.array([20.0, 12.0, 36.0], np.float32)
    bg = bg * make_vignette(w, h, strength=0.45)
    return bg.astype(np.float32), None


def _draw_stars(frame: np.ndarray, t: float, w: int, h: int, scale: float, sx: np.ndarray, sy: np.ndarray, sph: np.ndarray, sbr: np.ndarray) -> None:
    tw = sbr * (0.62 + 0.38 * np.sin(t * 2.2 + sph))
    cy = (sy - t * 12.0 * scale) % h
    add_glow_points(frame, sx, cy, tw, (205, 226, 255), glow_sigma=max(2.0, 4.5 * scale), core=0.65, glow=0.75)


def _init_stars(w: int, h: int, seed: int, count: int = 65):
    rng = np.random.default_rng(seed)
    return (
        rng.uniform(0.03 * w, 0.97 * w, count).astype(np.float32),
        rng.uniform(0.03 * h, 0.97 * h, count).astype(np.float32),
        rng.uniform(0.0, 6.28, count).astype(np.float32),
        rng.uniform(0.30, 0.90, count).astype(np.float32),
    )


def _render_seg1(out_path: str, cfg: dict[str, Any], w: int, h: int, fps: int, enc: str, draft: bool, bg_dir: str | None) -> None:
    scale = w / 1920.0
    dur = float(cfg["durations"]["seg1"])
    n_frames = max(1, int(round(dur * fps)))
    bg, wall = _make_backdrop(w, h, bg_dir, 101)
    sx, sy, sph, sbr = _init_stars(w, h, 101)

    kicker = to_sprite(render_text_image([(cfg["opening_kicker"], FONT_THIN, max(14, int(24 * scale)), (185, 208, 245, 210))], pad=6))
    title = glow_sprite(
        render_gradient_text(cfg["opening_title"], FONT_FLOW, max(28, int(82 * scale)), (255, 250, 232), (255, 192, 130), pad=10),
        (255, 198, 125), radius=max(4.0, 11.0 * scale), strength=0.72,
    )
    sub = glow_sprite(
        render_text_image([(cfg["opening_sub"], FONT_REG, max(16, int(34 * scale)), (225, 236, 255, 235))], pad=8),
        (135, 195, 255), radius=max(3.0, 6.0 * scale), strength=0.45,
    )

    proc = open_video_writer(out_path, w, h, fps, crf=20 if draft else 16, preset="veryfast" if draft else "medium", gop=fps, encoder=enc)
    prog = SegmentProgress(out_path, n_frames)
    try:
        for fi in range(n_frames):
            t = fi / float(fps)
            frame = wall.render(t).astype(np.float32) * 0.42 if wall is not None else bg.copy()
            _draw_stars(frame, t, w, h, scale, sx, sy, sph, sbr)
            fade = float(smoothstep(seg_progress(t, 0.25, 1.15)) * (1.0 - smoothstep(seg_progress(t, dur - 0.9, dur - 0.05))))
            if fade > 0.005:
                dy = 22.0 * scale * (1.0 - ease_out(seg_progress(t, 0.25, 1.25)))
                blit_sprite(frame, kicker, w * 0.5, h * 0.34 + dy * 0.5, fade * 0.85)
                blit_sprite(frame, title, w * 0.5, h * 0.47 + dy, fade)
                blit_sprite(frame, sub, w * 0.5, h * 0.60 + dy * 0.7, fade * float(smoothstep(seg_progress(t, 0.75, 1.45))))
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi + 1)
    finally:
        close_video_writer(proc)


def _render_seg2(out_path: str, cfg: dict[str, Any], w: int, h: int, fps: int, enc: str, draft: bool, bg_dir: str | None, t_offset: float) -> None:
    scale = w / 1920.0
    dur = float(cfg["durations"]["seg2"])
    n_frames = max(1, int(round(dur * fps)))
    bg, wall = _make_backdrop(w, h, bg_dir, 202)
    sx, sy, sph, sbr = _init_stars(w, h, 202)

    # 预渲染每个滚动条目（职位标题 + 成员名）
    rows: list[tuple[Any, float]] = []
    y_cursor = 0.0
    for grp in cfg["credits_groups"]:
        role_spr = glow_sprite(
            render_gradient_text(grp["role"], FONT_BOLD, max(16, int(34 * scale)), (255, 232, 180), (255, 185, 118), pad=6),
            (255, 195, 120), radius=max(2.5, 6.0 * scale), strength=0.45,
        )
        rows.append((role_spr, y_cursor))
        y_cursor += 58.0 * scale
        for name in grp["names"]:
            name_spr = to_sprite(render_text_image([(name, FONT_REG, max(18, int(40 * scale)), (242, 246, 255, 245))], pad=6))
            rows.append((name_spr, y_cursor))
            y_cursor += 54.0 * scale
        y_cursor += 46.0 * scale

    total_scroll_h = y_cursor
    y_start = h * 0.92
    y_end = -total_scroll_h + h * 0.14

    proc = open_video_writer(out_path, w, h, fps, crf=20 if draft else 16, preset="veryfast" if draft else "medium", gop=fps, encoder=enc)
    prog = SegmentProgress(out_path, n_frames)
    try:
        for fi in range(n_frames):
            t = fi / float(fps)
            frame = wall.render(t_offset + t).astype(np.float32) * 0.42 if wall is not None else bg.copy()
            _draw_stars(frame, t_offset + t, w, h, scale, sx, sy, sph, sbr)

            p = fi / max(1.0, float(n_frames - 1))
            base_y = y_start + (y_end - y_start) * p
            for spr, dy in rows:
                cy = base_y + dy
                if cy < -80 * scale or cy > h + 80 * scale:
                    continue
                # 宽平顶高亮区：画面中部 28%~72% 保持满亮度，上下柔和衰减
                ny = cy / float(h)
                if ny < 0.28:
                    op = smoothstep(ny / 0.28)
                elif ny > 0.72:
                    op = smoothstep((1.0 - ny) / 0.28)
                else:
                    op = 1.0
                if op > 0.01:
                    blit_sprite(frame, spr, w * 0.5, cy, float(op))

            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi + 1)
    finally:
        close_video_writer(proc)


def _render_seg3(out_path: str, cfg: dict[str, Any], w: int, h: int, fps: int, enc: str, draft: bool, bg_dir: str | None, t_offset: float) -> None:
    scale = w / 1920.0
    dur = float(cfg["durations"]["seg3"])
    n_frames = max(1, int(round(dur * fps)))
    bg, wall = _make_backdrop(w, h, bg_dir, 303)
    sx, sy, sph, sbr = _init_stars(w, h, 303)

    words = cfg.get("wish_words") or DEFAULT_CONFIG["wish_words"]
    rng = np.random.default_rng(303)
    sprites = []
    n_w = len(words)
    cols = max(3, min(4, int(math.ceil(math.sqrt(n_w)))))
    rows_n = max(1, int(math.ceil(n_w / cols)))
    for i, word in enumerate(words):
        top_c, bot_c, glow_c = _PALETTES[i % len(_PALETTES)]
        fsize = max(20, int(round(rng.uniform(44, 62) * scale)))
        font_p = FONT_FLOW if i % 2 == 0 else FONT_KAI
        spr = glow_sprite(render_gradient_text(word, font_p, fsize, top_c, bot_c, pad=8), glow_c, radius=max(3.0, 9.0 * scale), strength=0.70)
        r, c = divmod(i, cols)
        x0 = w * (0.14 + 0.72 * ((c + 0.5) / cols)) + rng.uniform(-32, 32) * scale
        y0 = h * (0.16 + 0.68 * ((r + 0.5) / rows_n)) + rng.uniform(-24, 24) * scale
        t_enter = 0.2 + (i / max(1, n_w)) * (dur * 0.35)
        sprites.append((spr, x0, y0, t_enter, rng.uniform(0.0, 6.28)))

    proc = open_video_writer(out_path, w, h, fps, crf=20 if draft else 16, preset="veryfast" if draft else "medium", gop=fps, encoder=enc)
    prog = SegmentProgress(out_path, n_frames)
    try:
        for fi in range(n_frames):
            t = fi / float(fps)
            frame = wall.render(t_offset + t).astype(np.float32) * 0.42 if wall is not None else bg.copy()
            _draw_stars(frame, t_offset + t, w, h, scale, sx, sy, sph, sbr)

            swirl = ease_in_out(seg_progress(t, dur - 2.2, dur - 0.15))
            for spr, x0, y0, t_in, ph in sprites:
                op_in = smoothstep(seg_progress(t, t_in, t_in + 0.75))
                op_out = 1.0 - smoothstep(seg_progress(t, dur - 1.4, dur - 0.15))
                op = float(op_in * op_out)
                if op <= 0.005:
                    continue
                fx = x0 + 10.0 * scale * math.sin(t * 1.1 + ph)
                fy = y0 + 8.0 * scale * math.cos(t * 0.9 + ph)
                # 尾段向画面中心旋聚
                cx = fx * (1.0 - swirl) + (w * 0.5) * swirl
                cy = fy * (1.0 - swirl) + (h * 0.5) * swirl
                blit_sprite(frame, spr, cx, cy, op)

            if swirl > 0.05:
                burst = math.sin(math.pi * min(1.0, swirl)) * 0.95
                add_glow_points(frame, [w * 0.5], [h * 0.5], [burst], (255, 228, 170), glow_sigma=max(12.0, 60.0 * scale), core=0.5, glow=1.2)

            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi + 1)
    finally:
        close_video_writer(proc)


def _render_seg4(out_path: str, cfg: dict[str, Any], w: int, h: int, fps: int, enc: str, draft: bool, bg_dir: str | None, t_offset: float) -> None:
    scale = w / 1920.0
    dur = float(cfg["durations"]["seg4"])
    n_frames = max(1, int(round(dur * fps)))
    bg, wall = _make_backdrop(w, h, bg_dir, 404)
    sx, sy, sph, sbr = _init_stars(w, h, 404)

    l1 = glow_sprite(
        render_gradient_text(cfg["finale_line1"], FONT_FLOW, max(24, int(68 * scale)), (255, 250, 232), (255, 200, 138), pad=10),
        (255, 205, 135), radius=max(4.0, 12.0 * scale), strength=0.78,
    )
    l2 = glow_sprite(
        render_gradient_text(cfg["finale_line2"], FONT_KAI, max(20, int(52 * scale)), (236, 246, 255), (156, 212, 255), pad=10),
        (135, 200, 255), radius=max(3.5, 10.0 * scale), strength=0.68,
    )

    proc = open_video_writer(out_path, w, h, fps, crf=20 if draft else 16, preset="veryfast" if draft else "medium", gop=fps, encoder=enc)
    prog = SegmentProgress(out_path, n_frames)
    try:
        for fi in range(n_frames):
            t = fi / float(fps)
            frame = wall.render(t_offset + t).astype(np.float32) * 0.42 if wall is not None else bg.copy()
            _draw_stars(frame, t_offset + t, w, h, scale, sx, sy, sph, sbr)
            op = float(smoothstep(seg_progress(t, 0.25, 1.15)) * (1.0 - smoothstep(seg_progress(t, dur - 0.9, dur - 0.05))))
            if op > 0.005:
                dy = 18.0 * scale * (1.0 - ease_out(seg_progress(t, 0.25, 1.20)))
                blit_sprite(frame, l1, w * 0.5, h * 0.43 + dy, op)
                op2 = op * float(smoothstep(seg_progress(t, 0.75, 1.55)))
                if op2 > 0.005:
                    blit_sprite(frame, l2, w * 0.5, h * 0.57 + dy * 0.7, op2)
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi + 1)
    finally:
        close_video_writer(proc)


def _render_seg5(out_path: str, cfg: dict[str, Any], w: int, h: int, fps: int, enc: str, draft: bool, bg_dir: str | None, logo_path: str | None, t_offset: float) -> None:
    scale = w / 1920.0
    dur = float(cfg["durations"]["seg5"])
    n_frames = max(1, int(round(dur * fps)))
    bg, wall = _make_backdrop(w, h, bg_dir, 505)
    sx, sy, sph, sbr = _init_stars(w, h, 505)

    logo_spr = None
    if logo_path and os.path.isfile(logo_path):
        logo_spr = load_logo_sprite(logo_path, max(96, int(round(220 * scale))))
    studio_spr = glow_sprite(
        render_gradient_text(cfg["studio_name"], FONT_BOLD, max(20, int(46 * scale)), (255, 248, 228), (255, 198, 138), pad=8),
        (255, 198, 130), radius=max(3.0, 9.0 * scale), strength=0.62,
    )
    slogan_spr = to_sprite(render_text_image([(cfg["outro_slogan"], FONT_REG, max(16, int(32 * scale)), (215, 232, 255, 230))], pad=8))

    proc = open_video_writer(out_path, w, h, fps, crf=20 if draft else 16, preset="veryfast" if draft else "medium", gop=fps, encoder=enc)
    prog = SegmentProgress(out_path, n_frames)
    try:
        for fi in range(n_frames):
            t = fi / float(fps)
            frame = wall.render(t_offset + t).astype(np.float32) * 0.42 if wall is not None else bg.copy()
            _draw_stars(frame, t_offset + t, w, h, scale, sx, sy, sph, sbr)
            op = float(smoothstep(seg_progress(t, 0.25, 1.15)) * (1.0 - smoothstep(seg_progress(t, dur - 1.1, dur - 0.05))))
            if op > 0.005:
                if logo_spr is not None:
                    sc = 0.92 + 0.08 * ease_out(seg_progress(t, 0.25, 1.25))
                    blit_sprite(frame, scale_sprite(logo_spr, sc), w * 0.5, h * 0.37, op)
                    blit_sprite(frame, studio_spr, w * 0.5, h * 0.57, op)
                    blit_sprite(frame, slogan_spr, w * 0.5, h * 0.67, op * 0.92)
                else:
                    blit_sprite(frame, studio_spr, w * 0.5, h * 0.45, op)
                    blit_sprite(frame, slogan_spr, w * 0.5, h * 0.57, op * 0.92)
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(fi + 1)
    finally:
        close_video_writer(proc)


def main() -> None:
    ap = argparse.ArgumentParser(description="星海五段式片尾报幕通用模板（多核增量 + 每核进度条）")
    ap.add_argument("--config", default="", help="自定义 JSON 配置文件路径")
    ap.add_argument("--init-config", default="", help="导出默认配置模板到指定 JSON 文件后退出")
    ap.add_argument("--audio", default="", help="可选：背景音乐音频/视频路径（自动淡入淡出混音）")
    ap.add_argument("--audio-start", type=float, default=0.0, help="背景音乐起始秒数")
    ap.add_argument("--bg-covers", default="", help="可选：专辑/剧照封面墙图片目录")
    ap.add_argument("--logo", default="", help="可选：片尾厂牌透明 PNG Logo 路径")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("-o", "--output", default="/tmp/end_credits_starlight.mp4")
    add_incremental_args(ap)
    a = ap.parse_args()

    if a.init_config:
        with open(a.init_config, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
        print(f"Exported template config -> {a.init_config}")
        return

    cfg = dict(DEFAULT_CONFIG)
    if a.config:
        with open(a.config, "r", encoding="utf-8") as f:
            user_cfg = json.load(f)
        if "durations" in user_cfg:
            merged_d = dict(DEFAULT_CONFIG["durations"])
            merged_d.update(user_cfg["durations"])
            user_cfg["durations"] = merged_d
        cfg.update(user_cfg)

    prof = build_render_profile(a, width=a.width, height=a.height, fps=a.fps)
    bg_dir = a.bg_covers or None
    logo_path = a.logo or None
    d = cfg["durations"]
    t1, t2, t3, t4, t5 = float(d["seg1"]), float(d["seg2"]), float(d["seg3"]), float(d["seg4"]), float(d["seg5"])
    total_dur = t1 + t2 + t3 + t4 + t5

    base_fp = {
        "w": prof.width, "h": prof.height, "fps": prof.fps, "enc": prof.encoder,
        "bg": covers_dir_fingerprint(bg_dir) if bg_dir else None,
    }
    specs = [
        SegmentSpec("seg1", {**base_fp, "k": cfg["opening_kicker"], "t": cfg["opening_title"], "s": cfg["opening_sub"], "d": t1},
                    worker_fn=_render_seg1, worker_args=(cfg, prof.width, prof.height, prof.fps, prof.encoder, prof.draft, bg_dir)),
        SegmentSpec("seg2", {**base_fp, "g": cfg["credits_groups"], "d": t2},
                    worker_fn=_render_seg2, worker_args=(cfg, prof.width, prof.height, prof.fps, prof.encoder, prof.draft, bg_dir, t1)),
        SegmentSpec("seg3", {**base_fp, "w_list": cfg["wish_words"], "d": t3},
                    worker_fn=_render_seg3, worker_args=(cfg, prof.width, prof.height, prof.fps, prof.encoder, prof.draft, bg_dir, t1 + t2)),
        SegmentSpec("seg4", {**base_fp, "l1": cfg["finale_line1"], "l2": cfg["finale_line2"], "d": t4},
                    worker_fn=_render_seg4, worker_args=(cfg, prof.width, prof.height, prof.fps, prof.encoder, prof.draft, bg_dir, t1 + t2 + t3)),
        SegmentSpec("seg5", {**base_fp, "st": cfg["studio_name"], "sl": cfg["outro_slogan"], "lg": file_fingerprint(logo_path) if logo_path else None, "d": t5},
                    worker_fn=_render_seg5, worker_args=(cfg, prof.width, prof.height, prof.fps, prof.encoder, prof.draft, bg_dir, logo_path, t1 + t2 + t3 + t4)),
    ]

    audio_filter = None
    if a.audio:
        fade_out_st = max(0.0, total_dur - 1.8)
        audio_filter = f"afade=t=in:st=0:d=1.2,afade=t=out:st={fade_out_st:.2f}:d=1.8"

    renderer = IncrementalRenderer(a.output, cache_dir=a.cache_dir or None)
    renderer.run(
        specs,
        only_segments=parse_segments_arg(a.segments),
        force=a.force,
        workers=prof.workers,
        audio_path=a.audio or None,
        audio_start=a.audio_start,
        audio_duration=total_dur,
        audio_filter=audio_filter,
    )


if __name__ == "__main__":
    main()
