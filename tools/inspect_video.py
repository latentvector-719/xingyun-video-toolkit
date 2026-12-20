#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用视频体检与审片拼图工具（省 token 审片神器）。

用法：
  # 1. 输出紧凑 JSON 元信息（时长/分辨率/fps/编码/码率/音轨/大小）
  .venv/bin/python tools/inspect_video.py path/to/video.mp4

  # 2. 生成 4x3 带时间戳的审片拼图（Contact Sheet，看 1 张图审全片）
  .venv/bin/python tools/inspect_video.py path/to/video.mp4 --grid /tmp/sheet.jpg --cols 4 --rows 3

  # 3. 抽取指定时间点截图（秒）
  .venv/bin/python tools/inspect_video.py path/to/video.mp4 --times 0.5,12.3,29.5 --out-dir /tmp/frames
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from lib import FONT_BOLD, get_ffmpeg, get_font, probe_video


def _fmt_ts(sec: float) -> str:
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:05.2f}"


def _grab_frame(ff: str, video_path: str, ts: float, tw: int, th: int) -> Image.Image:
    cmd = [
        ff, "-hide_banner", "-loglevel", "error",
        "-ss", f"{max(0.0, ts):.3f}",
        "-i", video_path,
        "-frames:v", "1",
        "-vf", f"scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.run(cmd, capture_output=True).stdout
    need = tw * th * 3
    if len(raw) < need:
        return Image.new("RGB", (tw, th), (0, 0, 0))
    arr = np.frombuffer(raw[:need], dtype=np.uint8).reshape(th, tw, 3)
    return Image.fromarray(arr, "RGB")


def make_contact_sheet(
    video_path: str,
    out_path: str,
    *,
    cols: int = 4,
    rows: int = 3,
    tile_w: int = 480,
    tile_h: int = 270,
    start_sec: float = 0.0,
    end_sec: float = 0.0,
) -> str:
    ff = get_ffmpeg()
    info = probe_video(video_path, ffmpeg_exe=ff)
    t0 = max(0.0, start_sec)
    t1 = end_sec if end_sec > t0 else max(t0 + 0.1, info.duration - 0.05)
    n = max(1, cols * rows)
    times = [t0 + (t1 - t0) * (i + 0.5) / n for i in range(n)]

    sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (16, 16, 20))
    draw = ImageDraw.Draw(sheet)
    font = get_font(FONT_BOLD, max(16, tile_h // 13))

    for idx, ts in enumerate(times):
        r, c = divmod(idx, cols)
        tile = _grab_frame(ff, video_path, ts, tile_w, tile_h)
        x0, y0 = c * tile_w, r * tile_h
        sheet.paste(tile, (x0, y0))
        label = f"#{idx + 1:02d}  {_fmt_ts(ts)}"
        draw.rectangle([x0 + 6, y0 + 6, x0 + 178, y0 + 36], fill=(0, 0, 0))
        draw.text((x0 + 12, y0 + 10), label, font=font, fill=(255, 240, 180))

    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    sheet.save(out_path, quality=90)
    return out_path


def extract_at_times(
    video_path: str,
    times: list[float],
    out_dir: str,
    *,
    width: int = 1280,
    height: int = 720,
) -> list[str]:
    ff = get_ffmpeg()
    os.makedirs(out_dir, exist_ok=True)
    saved: list[str] = []
    for i, ts in enumerate(times, 1):
        img = _grab_frame(ff, video_path, ts, width, height)
        p = os.path.join(out_dir, f"frame_{i:02d}_{ts:07.2f}s.jpg")
        img.save(p, quality=92)
        saved.append(p)
    return saved


def main() -> None:
    ap = argparse.ArgumentParser(description="视频元信息体检与带时间戳审片拼图工具")
    ap.add_argument("video", help="输入视频路径")
    ap.add_argument("--grid", default="", help="输出接触表拼图路径（如 /tmp/sheet.jpg）")
    ap.add_argument("--cols", type=int, default=4, help="拼图列数（默认 4）")
    ap.add_argument("--rows", type=int, default=3, help="拼图行数（默认 3）")
    ap.add_argument("--tile-w", type=int, default=480, help="单格宽（默认 480）")
    ap.add_argument("--tile-h", type=int, default=270, help="单格高（默认 270）")
    ap.add_argument("--start", type=float, default=0.0, help="拼图起始秒数")
    ap.add_argument("--end", type=float, default=0.0, help="拼图结束秒数（0 表示到片尾）")
    ap.add_argument("--times", default="", help="精确抽帧时间点，逗号分隔秒数（如 1.5,10,25.2）")
    ap.add_argument("--out-dir", default="/tmp/inspect_frames", help="--times 抽帧输出目录")
    a = ap.parse_args()

    info = probe_video(a.video)
    print(json.dumps(info.to_dict(), ensure_ascii=False))

    if a.grid:
        out = make_contact_sheet(
            a.video, a.grid, cols=a.cols, rows=a.rows,
            tile_w=a.tile_w, tile_h=a.tile_h, start_sec=a.start, end_sec=a.end,
        )
        print(f"ContactSheet: {out}")

    if a.times.strip():
        ts_list = [float(x.strip()) for x in a.times.split(",") if x.strip()]
        saved = extract_at_times(a.video, ts_list, a.out_dir)
        print(f"Frames({len(saved)}): {saved}")


if __name__ == "__main__":
    main()
