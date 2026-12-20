# -*- coding: utf-8 -*-
"""通用媒体读写与探测工具：视频元信息探测、FFmpeg 抽帧、立体声音频加载/写出、常用暗角遮罩。"""
from __future__ import annotations

import os
import re
import subprocess
import wave
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .ffmpeg_utils import get_ffmpeg


@dataclass
class VideoInfo:
    path: str
    size_mb: float
    duration: float
    width: int
    height: int
    fps: float
    video_codec: str
    audio_codec: str
    bitrate_kbps: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def probe_video(path: str, ffmpeg_exe: str | None = None) -> VideoInfo:
    """用内置 FFmpeg 一次性探测视频元数据（无需外部 ffprobe）。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Media file not found: {path}")
    ff = ffmpeg_exe or get_ffmpeg()
    r = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True, text=True)
    err = r.stderr

    dur = 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if m:
        dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))

    bitrate = 0
    m = re.search(r"bitrate:\s*(\d+)\s*kb/s", err)
    if m:
        bitrate = int(m.group(1))

    w, h, fps, vcodec, acodec = 0, 0, 0.0, "", ""
    for line in err.splitlines():
        if "Video:" in line and not vcodec:
            mv = re.search(r"Video:\s*([a-zA-Z0-9_]+)", line)
            if mv:
                vcodec = mv.group(1)
            ms = re.search(r",\s*(\d{2,5})x(\d{2,5})\b", line)
            if ms:
                w, h = int(ms.group(1)), int(ms.group(2))
            mf = re.search(r"(\d+(?:\.\d+)?)\s*fps", line)
            if mf:
                fps = float(mf.group(1))
        elif "Audio:" in line and not acodec:
            ma = re.search(r"Audio:\s*([a-zA-Z0-9_]+)", line)
            if ma:
                acodec = ma.group(1)

    return VideoInfo(
        path=os.path.abspath(path),
        size_mb=round(os.path.getsize(path) / (1024 * 1024), 2),
        duration=round(dur, 3),
        width=w,
        height=h,
        fps=round(fps, 3),
        video_codec=vcodec,
        audio_codec=acodec,
        bitrate_kbps=bitrate,
    )


def probe_duration(path: str, ffmpeg_exe: str | None = None) -> float:
    """快速返回音视频时长（秒）。"""
    return probe_video(path, ffmpeg_exe=ffmpeg_exe).duration


def extract_frames(
    video_path: str,
    start_sec: float,
    duration_sec: float,
    width: int,
    height: int,
    fps: int | float = 30,
    *,
    pix_fmt: str = "rgb24",
    ffmpeg_exe: str | None = None,
) -> np.ndarray:
    """使用 FFmpeg 快速按时间段解码并缩放视频帧，返回 shape=(N, H, W, 3) uint8 数组。"""
    ff = ffmpeg_exe or get_ffmpeg()
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps}"
    )
    cmd = [
        ff, "-hide_banner", "-loglevel", "error",
        "-ss", f"{max(0.0, start_sec):.3f}",
        "-t", f"{max(0.01, duration_sec):.3f}",
        "-i", video_path,
        "-vf", vf,
        "-f", "rawvideo", "-pix_fmt", pix_fmt, "-",
    ]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    frame_bytes = width * height * 3
    n = len(raw) // frame_bytes
    if n == 0:
        return np.zeros((0, height, width, 3), dtype=np.uint8)
    return np.frombuffer(raw[: n * frame_bytes], dtype=np.uint8).reshape(n, height, width, 3).copy()


def load_audio_stereo(
    path: str,
    start_sec: float = 0.0,
    duration_sec: float | None = None,
    sr: int = 48000,
    *,
    ffmpeg_exe: str | None = None,
) -> np.ndarray:
    """读取音视频中的立体声 float32 音频（shape=(N, 2)，范围 [-1, 1]）。"""
    ff = ffmpeg_exe or get_ffmpeg()
    cmd = [ff, "-hide_banner", "-loglevel", "error"]
    if start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    if duration_sec is not None:
        cmd.extend(["-t", f"{duration_sec:.3f}"])
    cmd.extend(["-i", path, "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"])
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // 8
    if n == 0:
        return np.zeros((0, 2), dtype=np.float32)
    return np.frombuffer(raw[: n * 8], dtype=np.float32).reshape(n, 2).copy()


def write_wav_stereo(out_path: str, audio: np.ndarray, sr: int = 48000) -> None:
    """将 float32 立体声数组（shape=(N, 2)）写出为 16-bit PCM WAV。"""
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    pcm = np.clip(audio, -1.0, 1.0)
    data = (pcm * 32767.0).astype(np.int16)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(data.tobytes())


def make_vignette(width: int, height: int, strength: float = 0.45, power: float = 2.0) -> np.ndarray:
    """生成平滑径向暗角乘数矩阵（shape=(H, W, 1), float32, 中心 1.0，四角 1.0 - strength）。"""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    nx = (xx - width * 0.5) / max(1.0, width * 0.5)
    ny = (yy - height * 0.5) / max(1.0, height * 0.5)
    r = np.clip(np.sqrt(nx * nx + ny * ny) / 1.4142135, 0.0, 1.0)
    mask = 1.0 - strength * (r ** power)
    return mask[..., None].astype(np.float32)
