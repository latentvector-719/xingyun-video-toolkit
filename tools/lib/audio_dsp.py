# -*- coding: utf-8 -*-
"""通用音频 DSP 与预告片音效合成基础库（tools.lib.audio_dsp）。

沉淀自单曲先导预告与全片预告片的音频处理管线，提供纯 NumPy 实现的：
- 二阶串联时变低通滤波器（Time-Varying Low-Pass Filter，用于开场闷音与频谱扫频过渡）
- 脉冲响应卷积混响尾音（Convolution Reverb Tail，用于人声/器乐骤停后的空间残响）
- 低频音高下潜脉冲（Sub-Bass Pitch-Drop Pulse）与连续上扫渐强音（Riser Sweep）
- 立体声峰值归一化限幅（Peak Normalization）
"""
from __future__ import annotations

import numpy as np


def _ensure_stereo(audio: np.ndarray) -> np.ndarray:
    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        return np.stack([arr, arr], axis=1)
    if arr.ndim == 2 and arr.shape[1] == 2:
        return arr
    raise ValueError(f"Expected 1D mono or (N, 2) stereo array, got shape {arr.shape}")


def time_varying_lowpass(
    stereo: np.ndarray,
    cutoff_hz: np.ndarray | float,
    sr: int = 48000,
    poles: int = 2,
) -> np.ndarray:
    """多阶串联一阶 RC 时变低通滤波器（Time-Varying Low-Pass Filter）。

    适用于预告片“闷音 → 频谱展开（Filter Sweep）”平滑过渡，避免硬切频段带来的相位突变。

    参数:
        stereo: (N, 2) 立体声 float32 数组（或 1D 单声道数组，自动转为立体声）。
        cutoff_hz: 标量或长度为 N 的逐采样点截止频率曲线（Hz，最低钳位至 40 Hz）。
        sr: 采样率（默认 48000 Hz）。
        poles: 串联阶数（默认 2 阶，对应 -12 dB/oct 滚降斜率）。
    """
    out = _ensure_stereo(stereo).copy()
    n = len(out)
    if n == 0:
        return out

    if np.ndim(cutoff_hz) == 0:
        fc = np.full(n, float(cutoff_hz), dtype=np.float32)
    else:
        fc = np.asarray(cutoff_hz, dtype=np.float32)
        if len(fc) != n:
            raise ValueError(f"cutoff_hz length ({len(fc)}) must match audio length ({n})")

    dt = 1.0 / float(sr)
    rc = 1.0 / (2.0 * np.pi * np.maximum(fc, 40.0))
    alpha = (dt / (rc + dt)).astype(np.float32)

    for _ in range(max(1, int(poles))):
        y = np.empty_like(out)
        yl = float(out[0, 0])
        yr = float(out[0, 1])
        for i in range(n):
            a = float(alpha[i])
            yl += a * (float(out[i, 0]) - yl)
            yr += a * (float(out[i, 1]) - yr)
            y[i, 0] = yl
            y[i, 1] = yr
        out = y
    return out


def convolve_hall_reverb(
    stereo: np.ndarray,
    sr: int = 48000,
    decay: float = 1.55,
    ir_duration: float = 3.6,
    wet_gain: float = 0.025,
    smooth_taps: int = 22,
    seed: int = 1220,
) -> np.ndarray:
    """基于指数衰减随机脉冲响应（IR）的立体声卷积混响尾音生成。

    适用于副歌或关键台词骤停（Hard Cutoff）后，将末尾切片延展为自然衰减的大厅残响。
    """
    src = _ensure_stereo(stereo)
    ir_len = max(1, int(round(ir_duration * sr)))
    if len(src) == 0:
        return np.zeros((ir_len, 2), dtype=np.float32)

    win = np.hanning(len(src)).astype(np.float32)[:, None]
    windowed = src * win

    rng = np.random.default_rng(seed)
    t_ir = np.arange(ir_len, dtype=np.float32) / float(sr)
    env = np.exp(-t_ir * float(decay))
    kernel = np.ones(max(1, int(smooth_taps)), dtype=np.float32) / float(max(1, int(smooth_taps)))

    ir_l = np.convolve(rng.normal(0.0, 1.0, ir_len).astype(np.float32) * env, kernel, mode="same")
    ir_r = np.convolve(rng.normal(0.0, 1.0, ir_len).astype(np.float32) * env, kernel, mode="same")

    # 使用 FFT 卷积加速长尾 IR 运算
    n_fft = 1 << (len(windowed) + ir_len - 1).bit_length()
    wet_l = np.fft.irfft(np.fft.rfft(windowed[:, 0], n_fft) * np.fft.rfft(ir_l, n_fft), n_fft)[:ir_len]
    wet_r = np.fft.irfft(np.fft.rfft(windowed[:, 1], n_fft) * np.fft.rfft(ir_r, n_fft), n_fft)[:ir_len]
    return np.stack([wet_l, wet_r], axis=1).astype(np.float32) * float(wet_gain)


def synth_sub_pulse(
    sr: int = 48000,
    duration: float = 1.9,
    f_start: float = 66.0,
    f_end: float = 28.0,
    pitch_decay: float = 3.8,
    amp_decay: float = 1.75,
    attack: float = 0.035,
    gain: float = 0.35,
) -> np.ndarray:
    """合成低频音高下潜脉冲（Sub-Bass Pitch-Drop Pulse），返回 (N, 2) 立体声数组。"""
    n = max(1, int(round(duration * sr)))
    t = np.arange(n, dtype=np.float32) / float(sr)
    freq = float(f_end) + (float(f_start) - float(f_end)) * np.exp(-t * float(pitch_decay))
    att = 0.5 * (1.0 - np.cos(np.pi * np.minimum(1.0, t / max(1e-4, float(attack)))))
    sig = np.sin(2.0 * np.pi * np.cumsum(freq) / float(sr)) * att * np.exp(-t * float(amp_decay)) * float(gain)
    return np.stack([sig, sig], axis=1).astype(np.float32)


def synth_riser(
    sr: int = 48000,
    duration: float = 2.0,
    f_start: float = 90.0,
    f_end: float = 520.0,
    gain: float = 0.16,
) -> np.ndarray:
    """合成连续频谱上扫渐强音（Riser Sweep），返回 (N, 2) 立体声数组。"""
    n = max(1, int(round(duration * sr)))
    t = np.arange(n, dtype=np.float32) / float(sr)
    u = t / max(1e-4, float(duration))
    freq = float(f_start) * ((float(f_end) / max(1.0, float(f_start))) ** (u ** 1.6))
    phase = 2.0 * np.pi * np.cumsum(freq) / float(sr)
    env = (u ** 2.2) * np.clip((1.0 - u) / 0.06, 0.0, 1.0)
    sig = (0.72 * np.sin(phase) + 0.28 * np.sin(2.0 * phase)) * env * float(gain)
    return np.stack([sig, sig], axis=1).astype(np.float32)


def normalize_peak(stereo: np.ndarray, target_peak: float = 0.95) -> np.ndarray:
    """立体声峰值归一化限幅，防止 PCM 导出削波失真（Clipping）。"""
    arr = _ensure_stereo(stereo)
    peak = float(np.abs(arr).max()) if len(arr) > 0 else 0.0
    if peak > float(target_peak) and peak > 1e-8:
        return (arr * (float(target_peak) / peak)).astype(np.float32)
    return arr.astype(np.float32)
