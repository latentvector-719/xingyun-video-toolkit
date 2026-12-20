# -*- coding: utf-8 -*-
"""FFmpeg 通用工具：路径获取、原始帧管道写入、音频加载/包络、无损拼接与音视频封装。"""
from __future__ import annotations

import os
import subprocess
from typing import Sequence

import imageio_ffmpeg
import numpy as np


def get_ffmpeg() -> str:
    """返回工作区内置的 FFmpeg 可执行文件路径。"""
    return imageio_ffmpeg.get_ffmpeg_exe()


_HW_ENCODER_CACHE: dict[str, str] = {}


def detect_hw_encoder(ffmpeg_exe: str | None = None, codec: str = "h264") -> str:
    """探测本机可用的硬件编码器（优先 Intel QSV），不可用则回退软件编码（libx264 / libx265）。"""
    ff = ffmpeg_exe or get_ffmpeg()
    cache_key = f"{ff}::{codec}"
    if cache_key in _HW_ENCODER_CACHE:
        return _HW_ENCODER_CACHE[cache_key]
    candidates = (("hevc_qsv", "nv12"),) if codec == "hevc" else (("h264_qsv", "nv12"),)
    fallback = "libx265" if codec == "hevc" else "libx264"
    for enc, pix in candidates:
        try:
            r = subprocess.run(
                [
                    ff, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=black:s=256x256:r=30:d=0.1",
                    "-c:v", enc, "-pix_fmt", pix, "-f", "null", "-",
                ],
                capture_output=True,
                timeout=10,
            )
            if r.returncode == 0:
                _HW_ENCODER_CACHE[cache_key] = enc
                return enc
        except Exception:
            pass
    _HW_ENCODER_CACHE[cache_key] = fallback
    return fallback


def resolve_encoder(encoder: str = "auto", ffmpeg_exe: str | None = None) -> str:
    """解析编码器名称：
      - auto -> 自动探测 h264_qsv / libx264
      - qsv / h264_qsv -> h264_qsv
      - libx264 -> libx264
      - hevc -> 自动探测 hevc_qsv / libx265
      - hevc_qsv -> hevc_qsv
      - libx265 -> libx265
    """
    key = (encoder or "auto").lower()
    if key == "auto":
        return detect_hw_encoder(ffmpeg_exe, codec="h264")
    if key in ("qsv", "h264_qsv"):
        return "h264_qsv"
    if key == "hevc":
        return detect_hw_encoder(ffmpeg_exe, codec="hevc")
    if key == "hevc_qsv":
        return "hevc_qsv"
    if key in ("libx265", "x265"):
        return "libx265"
    return "libx264"


def open_video_writer(
    out_path: str,
    width: int = 1920,
    height: int = 1080,
    fps: int | float = 30,
    *,
    pix_fmt_in: str = "rgb24",
    crf: int = 16,
    preset: str = "medium",
    gop: int | None = None,
    faststart: bool = False,
    encoder: str = "libx264",
    ffmpeg_exe: str | None = None,
) -> subprocess.Popen:
    """打开一个接受原始帧字节流（rgb24 / bgr24）的 FFmpeg H.264 编码进程（支持 libx264 与 Intel h264_qsv）。"""
    ff = ffmpeg_exe or get_ffmpeg()
    enc = resolve_encoder(encoder, ff)
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    cmd = [
        ff, "-y", "-v", "error",
        "-f", "rawvideo",
        "-pix_fmt", pix_fmt_in,
        "-s", f"{width}x{height}",
        "-r", str(fps),
        "-i", "-",
    ]
    if enc == "h264_qsv":
        qsv_q = max(14, min(28, crf + 2))
        qsv_preset = "faster" if preset in ("ultrafast", "superfast", "veryfast", "faster", "fast") else "medium"
        cmd += [
            "-c:v", "h264_qsv",
            "-global_quality", str(qsv_q),
            "-preset", qsv_preset,
            "-pix_fmt", "nv12",
        ]
    elif enc == "hevc_qsv":
        qsv_q = max(15, min(30, crf + 3))
        qsv_preset = "faster" if preset in ("ultrafast", "superfast", "veryfast", "faster", "fast") else "medium"
        cmd += [
            "-c:v", "hevc_qsv",
            "-global_quality", str(qsv_q),
            "-preset", qsv_preset,
            "-pix_fmt", "nv12",
            "-tag:v", "hvc1",
        ]
    elif enc == "libx265":
        cmd += [
            "-c:v", "libx265",
            "-preset", preset,
            "-crf", str(crf + 2),
            "-pix_fmt", "yuv420p",
            "-tag:v", "hvc1",
        ]
    else:
        cmd += [
            "-c:v", "libx264",
            "-preset", preset,
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
        ]
    if gop is not None:
        cmd += ["-g", str(gop)]
        if enc not in ("h264_qsv", "hevc_qsv"):
            cmd += ["-keyint_min", str(gop)]
    if faststart:
        cmd += ["-movflags", "+faststart"]
    cmd.append(out_path)
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def close_video_writer(proc: subprocess.Popen) -> None:
    """安全关闭管道并校验 FFmpeg 退出码。"""
    if proc.stdin and not proc.stdin.closed:
        proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg writer exited with code {rc}")


def load_audio_mono(
    audio_path: str,
    start: float = 0.0,
    duration: float | None = None,
    sr: int = 48000,
    ffmpeg_exe: str | None = None,
) -> np.ndarray:
    """使用 FFmpeg 解码任意音视频文件为 [-1, 1] float32 单声道波形。"""
    ff = ffmpeg_exe or get_ffmpeg()
    cmd = [ff, "-v", "error"]
    if start > 0:
        cmd += ["-ss", f"{start}"]
    if duration is not None:
        cmd += ["-t", f"{duration}"]
    cmd += ["-i", audio_path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    raw = subprocess.check_output(cmd)
    return np.frombuffer(raw, dtype=np.float32)


def compute_audio_rms(pcm: np.ndarray, sr: int = 48000, rate_hz: int = 80) -> np.ndarray:
    """计算归一化 RMS 能量包络（默认 80Hz 采样密度，适合音乐波形/节奏驱动）。"""
    win = max(1, sr // rate_hz)
    n_win = len(pcm) // win
    if n_win <= 0:
        return np.zeros(1, dtype=np.float32)
    rms = np.sqrt(np.mean(pcm[: n_win * win].reshape(n_win, win) ** 2, axis=1) + 1e-12)
    peak = float(np.percentile(rms, 99))
    return (rms / max(1e-6, peak)).astype(np.float32)


def concat_and_mux(
    segment_paths: Sequence[str],
    out_path: str,
    *,
    concat_list_path: str,
    audio_path: str | None = None,
    audio_start: float = 0.0,
    audio_duration: float | None = None,
    audio_filter: str | None = None,
    audio_bitrate: str = "256k",
    audio_sr: int = 48000,
    copy_audio: bool = False,
    ffmpeg_exe: str | None = None,
) -> None:
    """无损拼接分段视频（-c:v copy），可选混入音轨与音频滤镜并输出 faststart MP4。"""
    ff = ffmpeg_exe or get_ffmpeg()
    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(concat_list_path, "w", encoding="utf-8") as cf:
        for sp in segment_paths:
            norm = os.path.abspath(sp).replace("\\", "/")
            cf.write(f"file '{norm}'\n")

    cmd = [ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", concat_list_path]
    if audio_path is not None:
        if audio_start > 0:
            cmd += ["-ss", f"{audio_start}"]
        if audio_duration is not None:
            cmd += ["-t", f"{audio_duration}"]
        cmd += ["-i", audio_path, "-map", "0:v", "-map", "1:a", "-c:v", "copy"]
        if copy_audio and not audio_filter:
            cmd += ["-c:a", "copy"]
        else:
            if audio_filter:
                cmd += ["-af", audio_filter]
            cmd += ["-c:a", "aac", "-b:a", audio_bitrate, "-ar", str(audio_sr), "-ac", "2"]
        cmd += ["-movflags", "+faststart", "-shortest", out_path]
    else:
        cmd += ["-c:v", "copy", "-movflags", "+faststart", out_path]

    subprocess.run(cmd, check=True)
