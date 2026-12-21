#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用 4K60fps 源视频 SRT 字幕高速叠加引擎（原地 uint8 ROI 合成 + 无痕斜体 + 传统竖排 + 透传区间）。

核心特性：
- 零全帧 float32 拷贝：FFmpeg `-ss` 前置快寻管道解码 + 主帧保持 uint8，仅对字幕边界框执行原地 float32 ROI 混叠；
- 预乘 Alpha 水平斜体错切（`--italic-deg`）+ 跨平台零缺字字体回退链；
- 双版式支持：下三分之一安全区横排（`horizontal`）与右侧传统竖排书信（`vertical`，支持中英数字混排居中）；
- 纯透传区间（`--passthrough "start-end,..."`）：避开视频中已有的硬字幕/过场段，零叠字；
- 内置 `--demo` 零素材演示模式，可直接预览横排斜体 + 透传区间 + 右侧竖排三段效果。

用法：
  # 1. 无外部素材试跑演示（横排斜体 / 透传跳过 / 右侧竖排混排）
  .venv/bin/python tools/render_srt_subtitles.py --demo --draft --workers 3 -o /tmp/srt_demo.mp4

  # 2. 为真实源视频叠加标准 .srt 字幕（支持多核分段增量缓存与透传区间）
  .venv/bin/python tools/render_srt_subtitles.py --video input.mp4 --srt subs.srt --italic-deg 11 --passthrough "12.0-18.5,45.0-52.0" --workers 4 -o output_subbed.mp4
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from lib import (
    BUNDLED_BRUSH_FALLBACKS,
    FONT_BRUSH,
    FONT_WENKAI,
    IncrementalRenderer,
    SegmentProgress,
    SegmentSpec,
    Sprite,
    add_incremental_args,
    blit_sprite_uint8,
    build_render_profile,
    close_video_writer,
    font_for_char,
    get_ffmpeg,
    get_font,
    glow_sprite,
    open_video_writer,
    parse_segments_arg,
    probe_video,
    render_text_image,
    scale_sprite,
    seg_progress,
    shear_rgba_italic,
    smoothstep,
)

THEMES: dict[str, dict] = {
    "starlight": {
        "fill": (244, 248, 255, 255),
        "glow": (118, 178, 255),
        "scrim": (12, 18, 36),
    },
    "warm_gold": {
        "fill": (255, 248, 232, 255),
        "glow": (255, 178, 108),
        "scrim": (28, 18, 12),
    },
    "rose_dusk": {
        "fill": (255, 244, 248, 255),
        "glow": (224, 118, 168),
        "scrim": (28, 12, 22),
    },
}

_SRT_TIME_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})")


@dataclass
class SrtCue:
    t0: float
    t1: float
    text: str
    layout: str = ""  # 可选单条覆盖布局


def parse_srt(path: str) -> list[SrtCue]:
    """解析标准 UTF-8 SRT 字幕文件。"""
    with open(path, "r", encoding="utf-8-sig") as f:
        raw = f.read()
    blocks = re.split(r"\r?\n\r?\n+", raw.strip())
    cues: list[SrtCue] = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        m = None
        idx_time = -1
        for i, ln in enumerate(lines):
            m = _SRT_TIME_RE.search(ln)
            if m:
                idx_time = i
                break
        if not m or idx_time < 0:
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(x) for x in m.groups())
        t0 = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
        t1 = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
        body = "\n".join(lines[idx_time + 1 :]).strip()
        if body and t1 > t0:
            cues.append(SrtCue(t0=t0, t1=t1, text=body))
    return cues


def parse_passthrough(spec: str) -> list[tuple[float, float]]:
    ranges: list[tuple[float, float]] = []
    if not spec.strip():
        return ranges
    for part in spec.split(","):
        part = part.strip()
        if "-" not in part:
            continue
        a, b = part.split("-", 1)
        t0, t1 = float(a.strip()), float(b.strip())
        if t1 > t0:
            ranges.append((t0, t1))
    return ranges


def _in_passthrough(t: float, ranges: list[tuple[float, float]]) -> bool:
    return any(a <= t <= b for a, b in ranges)


def _render_vertical_text_rgba(text: str, font_path: str, size: int, fill: tuple[int, int, int, int], italic_deg: float = 0.0) -> Image.Image:
    """渲染传统右侧竖排书信文本，自动将连续 ASCII/数字作为整体水平居中排入竖列。"""
    # 将连续数字/英文字母切分为独立 token，其余中文按单字竖排
    tokens = re.findall(r"[A-Za-z0-9.:+-]+|[^\s]", text.replace("\n", " "))
    if not tokens:
        return Image.new("RGBA", (8, 8), (0, 0, 0, 0))

    max_per_col = 11
    cols = [tokens[i : i + max_per_col] for i in range(0, len(tokens), max_per_col)]
    col_w = int(round(size * 1.45))
    row_h = int(round(size * 1.12))
    pad = 24
    w = len(cols) * col_w + 2 * pad
    h = max(len(c) for c in cols) * row_h + 2 * pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 从右向左排布多列（传统书信顺序）
    for ci, col_tokens in enumerate(cols):
        cx = w - pad - ci * col_w - col_w // 2
        for ri, tok in enumerate(col_tokens):
            cy = pad + ri * row_h + row_h // 2
            is_ascii = tok.isascii() and len(tok) > 1
            f_sz = int(round(size * (0.58 if is_ascii else 1.0)))
            fp = font_for_char(tok[0], font_path, BUNDLED_BRUSH_FALLBACKS)
            font = get_font(fp, f_sz)
            d.text((cx, cy), tok, font=font, fill=fill, anchor="mm")

    if abs(italic_deg) > 0.1:
        img = shear_rgba_italic(img, italic_deg)
    return img


def _build_cue_sprite(cue: SrtCue, layout: str, theme_name: str, font_size: int, italic_deg: float, scale: float) -> Sprite:
    th = THEMES.get(theme_name, THEMES["starlight"])
    eff_layout = cue.layout or layout
    if eff_layout == "vertical":
        rgba = _render_vertical_text_rgba(cue.text, FONT_WENKAI, int(round(font_size * 0.78)), th["fill"], italic_deg=italic_deg * 0.4)
    else:
        lines = [(ln, FONT_BRUSH, font_size, th["fill"]) for ln in cue.text.splitlines() if ln.strip()]
        rgba = render_text_image(lines, pad=8, italic_deg=italic_deg, fallbacks=BUNDLED_BRUSH_FALLBACKS)
    spr = glow_sprite(rgba, th["glow"], 10.0, 0.72, shadow_radius=4.5, shadow_strength=0.78)
    return scale_sprite(spr, scale)


def _apply_lower_scrim_u8(frame_u8: np.ndarray, opacity: float, scrim_bgr: tuple[int, int, int]) -> None:
    """在底部安全区原地叠加柔和压暗遮罩（零全帧拷贝，仅操作底部 26% ROI）。"""
    if opacity <= 0.01:
        return
    h = frame_u8.shape[0]
    y0 = int(round(h * 0.74))
    sub = frame_u8[y0:, :]
    grad = np.linspace(0.0, 1.0, h - y0, dtype=np.float32)[:, None, None] ** 1.4 * (0.48 * opacity)
    roi = sub.astype(np.float32)
    roi = roi * (1.0 - grad) + np.array(scrim_bgr, dtype=np.float32)[None, None, :] * grad
    frame_u8[y0:, :] = np.clip(roi, 0, 255).astype(np.uint8)


def _procedural_demo_frame_u8(w: int, h: int, t: float, seg_idx: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / max(1.0, w * 0.5)
    ny = (yy - h * 0.5) / max(1.0, h * 0.5)
    palettes = [
        ((32, 26, 56), (92, 138, 210)),
        ((46, 36, 42), (165, 132, 88)),
        ((38, 24, 48), (112, 152, 224)),
    ]
    c1, c2 = palettes[seg_idx % len(palettes)]
    beam = np.exp(-((nx - 0.28 * np.sin(t * 0.9 + seg_idx)) * 2.0) ** 2 - (ny * 1.1) ** 2)
    rad = np.clip(1.0 - np.sqrt(nx * nx * 0.7 + ny * ny * 0.8) * 0.8, 0.0, 1.0)
    bg = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        bg[..., ch] = 10.0 + c1[ch] * rad + c2[ch] * 0.45 * beam
    return np.clip(bg, 0, 255).astype(np.uint8)


def _worker_segment(
    out_path: str,
    t0: float,
    t1: float,
    video_path: str,
    cues: list[SrtCue],
    passthrough: list[tuple[float, float]],
    prof,
    layout: str,
    theme_name: str,
    font_size: int,
    italic_deg: float,
    seg_idx: int,
) -> None:
    S = prof.width / 1920.0
    n_frames = max(1, int(round((t1 - t0) * prof.fps)))
    seg_cues = [c for c in cues if c.t1 >= t0 - 0.1 and c.t0 <= t1 + 0.1]
    spr_cache = {i: _build_cue_sprite(c, layout, theme_name, font_size, italic_deg, S) for i, c in enumerate(seg_cues)}
    scrim_bgr = THEMES.get(theme_name, THEMES["starlight"])["scrim"][::-1]

    dec_proc = None
    if video_path:
        ff = get_ffmpeg()
        dec_cmd = [
            ff, "-v", "error",
            "-ss", f"{max(0.0, t0):.4f}",
            "-i", video_path,
            "-t", f"{(t1 - t0) + 0.08:.4f}",
            "-vf", f"scale={prof.width}:{prof.height}:flags=lanczos,fps={prof.fps}",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
        ]
        dec_proc = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE)
    frame_bytes = prof.width * prof.height * 3

    enc_proc = open_video_writer(
        out_path, prof.width, prof.height, prof.fps,
        crf=18 if not prof.draft else 23,
        preset="faster" if prof.draft else "medium",
        gop=prof.fps, encoder=prof.encoder,
    )
    prog = SegmentProgress(out_path, n_frames)
    last_frame = np.zeros((prof.height, prof.width, 3), dtype=np.uint8)

    try:
        for i in range(n_frames):
            t = t0 + i / float(prof.fps)
            if dec_proc is not None and dec_proc.stdout is not None:
                raw = dec_proc.stdout.read(frame_bytes)
                if len(raw) == frame_bytes:
                    frame_u8 = np.frombuffer(raw, dtype=np.uint8).reshape((prof.height, prof.width, 3)).copy()
                    last_frame = frame_u8
                else:
                    frame_u8 = last_frame.copy()
            else:
                frame_u8 = _procedural_demo_frame_u8(prof.width, prof.height, t, seg_idx)

            if not _in_passthrough(t, passthrough):
                for ci, cue in enumerate(seg_cues):
                    if cue.t0 <= t <= cue.t1:
                        fade_in = float(smoothstep(seg_progress(t, cue.t0, min(cue.t1, cue.t0 + 0.24))))
                        fade_out = 1.0 - float(smoothstep(seg_progress(t, max(cue.t0, cue.t1 - 0.24), cue.t1)))
                        op = fade_in * fade_out
                        eff_layout = cue.layout or layout
                        if eff_layout == "vertical":
                            blit_sprite_uint8(frame_u8, spr_cache[ci], 1720.0, 520.0, op, scale=S, bgr=True)
                        else:
                            _apply_lower_scrim_u8(frame_u8, op, scrim_bgr)
                            blit_sprite_uint8(frame_u8, spr_cache[ci], 960.0, 915.0, op, scale=S, bgr=True)

            enc_proc.stdin.write(frame_u8.tobytes())
            prog.update(i + 1)
    finally:
        close_video_writer(enc_proc)
        if dec_proc is not None:
            if dec_proc.stdout:
                dec_proc.stdout.close()
            dec_proc.wait()


def main() -> None:
    ap = argparse.ArgumentParser(description="通用 4K60fps 源视频 SRT 字幕高速叠加引擎")
    ap.add_argument("--video", default="", help="源视频路径（留空并指定 --demo 时运行内置演示）")
    ap.add_argument("--srt", default="", help="标准 .srt 字幕文件路径")
    ap.add_argument("--demo", action="store_true", help="零素材演示模式（展示横排斜体 + 透传跳过 + 右侧竖排）")
    ap.add_argument("--layout", default="horizontal", choices=["horizontal", "vertical"], help="默认排版方向")
    ap.add_argument("--theme", default="starlight", choices=list(THEMES.keys()), help="配色主题")
    ap.add_argument("--font-size", type=int, default=66, help="1080p 基准字号")
    ap.add_argument("--italic-deg", type=float, default=11.0, help="水平斜体错切角度（0 为正体）")
    ap.add_argument("--passthrough", default="", help="透传不叠字时间区间，如 '12.0-18.5,45.0-52.0'")
    ap.add_argument("--seg-sec", type=float, default=15.0, help="多核增量分段时长（秒）")
    ap.add_argument("-o", "--output", default="subtitled_output.mp4")
    add_incremental_args(ap)
    args = ap.parse_args()

    if not args.demo and (not args.video or not os.path.isfile(args.video)):
        ap.error("请提供有效 --video 路径，或使用 --demo 运行零素材演示模式。")

    if args.demo:
        total_dur = 9.0
        w, h, fps = 1920, 1080, 30
        cues = [
            SrtCue(0.25, 2.85, "穿过漫长黑夜，终会遇见满天星光", layout="horizontal"),
            SrtCue(3.25, 5.75, "（此段位于透传区间，不会叠加）", layout="horizontal"),
            SrtCue(6.20, 8.80, "二零二六星海远航，愿每一份热爱都有回响 2026", layout="vertical"),
        ]
        passthrough = [(3.0, 6.0)]
        seg_sec = 3.0
        video_path = ""
    else:
        info = probe_video(args.video)
        total_dur = info.duration
        w, h, fps = info.width, info.height, max(1, int(round(info.fps)))
        cues = parse_srt(args.srt) if (args.srt and os.path.isfile(args.srt)) else []
        passthrough = parse_passthrough(args.passthrough)
        seg_sec = max(2.0, float(args.seg_sec))
        video_path = args.video

    prof = build_render_profile(args, width=w, height=h, fps=fps)
    out = args.output
    if prof.draft and not out.endswith("_draft.mp4"):
        base, ext = os.path.splitext(out)
        out = f"{base}_draft{ext}"

    renderer = IncrementalRenderer(
        out,
        cache_dir=args.cache_dir or None,
        cache_tag=f"{os.path.splitext(os.path.basename(out))[0]}_{prof.encoder}",
    )

    specs: list[SegmentSpec] = []
    t_cur = 0.0
    idx = 0
    prof_fp = {"w": prof.width, "h": prof.height, "fps": prof.fps, "enc": prof.encoder, "draft": prof.draft}
    while t_cur < total_dur - 1e-3:
        t_next = min(total_dur, t_cur + seg_sec)
        seg_cues = [(c.t0, c.t1, c.text, c.layout) for c in cues if c.t1 >= t_cur and c.t0 <= t_next]
        specs.append(
            SegmentSpec(
                name=f"seg_{idx:03d}",
                fingerprint={
                    "p": prof_fp,
                    "t": [round(t_cur, 3), round(t_next, 3)],
                    "cues": seg_cues,
                    "pt": passthrough,
                    "style": [args.layout, args.theme, args.font_size, args.italic_deg],
                    "v": 1,
                },
                worker_fn=_worker_segment,
                worker_args=(t_cur, t_next, video_path, cues, passthrough, prof, args.layout, args.theme, args.font_size, args.italic_deg, idx),
            )
        )
        t_cur = t_next
        idx += 1

    renderer.run(
        specs,
        only_segments=parse_segments_arg(args.segments),
        force=args.force,
        workers=prof.workers,
        audio_path=video_path or None,
        audio_duration=total_dur if video_path else None,
    )


if __name__ == "__main__":
    main()
