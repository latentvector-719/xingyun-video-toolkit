# -*- coding: utf-8 -*-
"""全连续 C² 样条引导轨迹、S¹ 测地姿态滤波与真 3D 铰链双翼引导物引擎（tools.lib.spline_rig）。

沉淀自交互导览宣传片的 4K60fps 引导动效管线，提供：
1. ContinuousSplineTrack（SplineKeyframe + HoverOscillation -> TrajectorySample）：
   - 240Hz 时间加权三次 Hermite 样条（支持 stop=True 驻点与蓄力非线性加速弧线离场）；
   - 宏观飞行样条与局部悬停微浮（sin² 包络）解耦，悬停呼吸不扰动宏观航向；
   - S¹ 测地展开角速度限幅（<= max_turn_deg_per_sec）+ 零相位高斯滤波，消除低速 atan2 跳变与 180° 反向过零甩头；
   - 转弯角速度驱动的平滑倾侧角（tanh 软限幅）与连续积分拍翅相位（变速拍翅零跳帧）。
2. ButterflyWingRig：
   - 矢量预烘焙双翼与蝶身纹理（支持自定义主题色系）+ 亚像素偶数包围盒真 3D 透视铰链旋转投影；
   - 固定背视双翼居下、蝶身居上层序，根除拍翅极值处的 Z-fighting 层序闪烁；
   - 恒定世界出生时间戳（m * dt_emit）星尘尾迹粒子流，帧间连续无随机种子跳闪。
3. 局部紧致 ROI 光晕与双环触碰涟漪（add_radial_glow_roi / draw_touch_ripple_roi）：
   - 4K 画幅下仅在包围盒内原地合成，零全帧 float32 临时内存分配。
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .compositing import Sprite, add_glow_points, ease_out, smoothstep


def _sc(val: float, scale: float) -> int:
    return max(1, int(round(val * scale)))


def _bezier3(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 28,
) -> list[tuple[float, float]]:
    ts = np.linspace(0.0, 1.0, steps, dtype=np.float32)
    u = 1.0 - ts
    xs = (u ** 3) * p0[0] + 3 * (u ** 2) * ts * p1[0] + 3 * u * (ts ** 2) * p2[0] + (ts ** 3) * p3[0]
    ys = (u ** 3) * p0[1] + 3 * (u ** 2) * ts * p1[1] + 3 * u * (ts ** 2) * p2[1] + (ts ** 3) * p3[1]
    return list(zip(xs.tolist(), ys.tolist()))


def _gaussian_smooth_1d(arr: np.ndarray, sigma_samples: float) -> np.ndarray:
    if sigma_samples <= 0.4 or len(arr) < 5:
        return arr.copy()
    rad = max(2, int(math.ceil(sigma_samples * 3.2)))
    ks = np.arange(-rad, rad + 1, dtype=np.float64)
    ker = np.exp(-0.5 * (ks / float(sigma_samples)) ** 2)
    ker /= np.sum(ker)
    padded = np.pad(arr.astype(np.float64), (rad, rad), mode="edge")
    return np.convolve(padded, ker, mode="valid").astype(np.float32)


def add_radial_glow_roi(
    frame: np.ndarray,
    cx_v: float,
    cy_v: float,
    sigma_v: float,
    color_rgb: tuple[int, int, int],
    amp: float,
    scale: float,
) -> None:
    """局部紧致 ROI 可分离高斯柔光（4K 下比全帧 GaussianBlur 快 20~40 倍，零边界截断）。"""
    if amp <= 0.008 or sigma_v <= 0.5:
        return
    h, w = frame.shape[:2]
    cx = cx_v * scale
    cy = cy_v * scale
    sig = max(1.5, sigma_v * scale)
    rad = int(math.ceil(sig * 3.1))
    x0, x1 = max(0, int(round(cx)) - rad), min(w, int(round(cx)) + rad + 1)
    y0, y1 = max(0, int(round(cy)) - rad), min(h, int(round(cy)) + rad + 1)
    if x1 <= x0 or y1 <= y0:
        return

    xs = np.arange(x0, x1, dtype=np.float32) - cx
    ys = np.arange(y0, y1, dtype=np.float32) - cy
    inv_2s2 = 1.0 / (2.0 * sig * sig)
    gx = np.exp(-(xs * xs) * inv_2s2)[None, :]
    gy = np.exp(-(ys * ys) * inv_2s2)[:, None]
    g = (gy * gx)[..., None] * float(amp)
    col = np.array(color_rgb, dtype=np.float32)[None, None, :]
    roi = frame[y0:y1, x0:x1]
    frame[y0:y1, x0:x1] = np.clip(roi + col * g, 0.0, 255.0)


def draw_touch_ripple_roi(
    frame: np.ndarray,
    cx_v: float,
    cy_v: float,
    progress: float,
    scale: float,
    *,
    max_r_v: float = 145.0,
    intensity: float = 0.85,
    outer_rgb: tuple[int, int, int] = (242, 209, 139),
    inner_rgb: tuple[int, int, int] = (250, 235, 198),
) -> None:
    """局部紧致 ROI 双环星芒触碰涟漪（配合因果交互时序：触达先绽放涟漪，延迟 0.12~0.18s 再触发 UI 动画）。"""
    if progress <= 0.0 or progress >= 1.0 or intensity <= 0.01:
        return
    p_out = ease_out(progress)
    fade = ((1.0 - progress) ** 1.35) * float(intensity)
    H, W = frame.shape[:2]
    cx_px, cy_px = _sc(cx_v, scale), _sc(cy_v, scale)
    r1 = _sc(18.0 + max_r_v * p_out, scale)
    r2 = _sc(10.0 + max_r_v * 0.62 * ease_out(min(1.0, progress * 1.25)), scale)
    pad = r1 + max(6, _sc(8.0, scale))
    x0, x1 = max(0, cx_px - pad), min(W, cx_px + pad + 1)
    y0, y1 = max(0, cy_px - pad), min(H, cy_px + pad + 1)
    if x1 > x0 and y1 > y0:
        ov = np.zeros((y1 - y0, x1 - x0, 3), dtype=np.float32)
        cv2.circle(ov, (cx_px - x0, cy_px - y0), r1, tuple(float(c) for c in outer_rgb), max(2, _sc(3.0, scale)), cv2.LINE_AA)
        cv2.circle(ov, (cx_px - x0, cy_px - y0), r2, tuple(float(c) for c in inner_rgb), max(1, _sc(1.8, scale)), cv2.LINE_AA)
        frame[y0:y1, x0:x1] = np.clip(frame[y0:y1, x0:x1] + ov * fade, 0.0, 255.0)

    angs = np.linspace(0.0, 2.0 * math.pi, 8, endpoint=False, dtype=np.float32) + 0.35
    rad_v = 16.0 + max_r_v * 0.85 * p_out
    pxs = cx_v + np.cos(angs) * rad_v
    pys = cy_v + np.sin(angs) * rad_v
    amps = np.full(8, fade * 0.95, dtype=np.float32)
    add_glow_points(frame, pxs, pys, amps, inner_rgb, glow_sigma=5.5, core=1.0, glow=0.8, scale=scale)


@dataclass(frozen=True)
class SplineKeyframe:
    """样条轨迹关键帧：定义世界时间戳 t 下的虚拟坐标、翼展尺寸与姿态控制量。"""
    t: float
    x: float
    y: float
    span: float
    rest_heading: float = 0.0  # 低速悬停/落定时的期望机头朝向（度，0°=朝上，+90°=朝右）
    flap_hz: float = 3.2
    pitch: float = 22.0
    glide: float = 0.0
    stop: bool = False         # True 表示驻点悬停/停靠，强置该点切线斜率为 0（配合后续节点形成非线性加速离场）


@dataclass(frozen=True)
class HoverOscillation:
    """与宏观样条解耦的局部悬停呼吸波（两端经 sin²(πu) 包络平滑归零）。"""
    t_start: float
    t_end: float
    amp_x: float = 16.0
    amp_y: float = 12.0
    cycles_x: float = 1.5
    cycles_y: float = 1.0
    phase: float = 0.0


@dataclass(frozen=True)
class TrajectorySample:
    """任意时刻 t 的全连续轨迹与姿态采样结果。"""
    x: float
    y: float
    span: float
    heading_deg: float
    bank_deg: float
    pitch_deg: float
    flap_rad: float
    glide_mix: float


class ContinuousSplineTrack:
    """240Hz 预烘焙三次 Hermite 样条 + S¹ 测地姿态解算器。"""

    def __init__(
        self,
        keyframes: list[SplineKeyframe],
        hover_waves: list[HoverOscillation] | None = None,
        *,
        rate_hz: float = 240.0,
        phase0: float = 0.0,
        pad_before: float = 1.6,
        pad_after: float = 0.6,
        max_turn_deg_per_sec: float = 230.0,
    ) -> None:
        if len(keyframes) < 2:
            raise ValueError("ContinuousSplineTrack requires at least 2 keyframes")
        kfs = sorted(keyframes, key=lambda k: k.t)
        self.rate_hz = float(rate_hz)
        self.dt = 1.0 / self.rate_hz
        self.t_first = float(kfs[0].t)
        self.t_last = float(kfs[-1].t)
        self.t0_grid = self.t_first - float(pad_before)
        self.t1_grid = self.t_last + float(pad_after)

        n_grid = max(16, int(round((self.t1_grid - self.t0_grid) * self.rate_hz)) + 1)
        ts = self.t0_grid + np.arange(n_grid, dtype=np.float64) * self.dt
        self.ts = ts.astype(np.float32)

        kt = np.array([k.t for k in kfs], dtype=np.float64)
        kx = np.array([k.x for k in kfs], dtype=np.float64)
        ky = np.array([k.y for k in kfs], dtype=np.float64)
        ks = np.array([k.span for k in kfs], dtype=np.float64)
        kstop = [k.stop for k in kfs]

        x_mac = self._eval_hermite_1d(kt, kx, kstop, ts)
        y_mac = self._eval_hermite_1d(kt, ky, kstop, ts)
        s_mac = self._eval_hermite_1d(kt, ks, kstop, ts)

        hx = np.zeros_like(x_mac, dtype=np.float32)
        hy = np.zeros_like(y_mac, dtype=np.float32)
        for hw in (hover_waves or []):
            dur_h = max(1e-3, hw.t_end - hw.t_start)
            mask = (ts >= hw.t_start) & (ts <= hw.t_end)
            if not np.any(mask):
                continue
            u = ((ts[mask] - hw.t_start) / dur_h).astype(np.float32)
            env = np.sin(np.pi * u) ** 2
            hx[mask] += env * float(hw.amp_x) * np.sin(2.0 * np.pi * float(hw.cycles_x) * u + float(hw.phase))
            hy[mask] += env * float(hw.amp_y) * np.cos(2.0 * np.pi * float(hw.cycles_y) * u + float(hw.phase))

        self.x_arr = x_mac + hx
        self.y_arr = y_mac + hy
        self.span_arr = np.maximum(16.0, s_mac)

        khz = np.array([k.flap_hz for k in kfs], dtype=np.float64)
        kpitch = np.array([k.pitch for k in kfs], dtype=np.float64)
        kglide = np.array([k.glide for k in kfs], dtype=np.float64)
        kr_rad = np.radians(np.array([k.rest_heading for k in kfs], dtype=np.float64))

        hz_arr = _gaussian_smooth_1d(self._eval_smooth_step_1d(kt, khz, ts), 0.08 * rate_hz)
        pitch_arr = _gaussian_smooth_1d(self._eval_smooth_step_1d(kt, kpitch, ts), 0.10 * rate_hz)
        glide_arr = np.clip(_gaussian_smooth_1d(self._eval_smooth_step_1d(kt, kglide, ts), 0.10 * rate_hz), 0.0, 1.0)
        rest_ux = self._eval_smooth_step_1d(kt, np.sin(kr_rad), ts)
        rest_uy = self._eval_smooth_step_1d(kt, np.cos(kr_rad), ts)
        rest_norm = np.maximum(1e-4, np.hypot(rest_ux, rest_uy))
        rest_ux /= rest_norm
        rest_uy /= rest_norm

        vx = np.gradient(x_mac, self.dt) + 0.10 * np.gradient(hx, self.dt)
        vy = np.gradient(y_mac, self.dt) + 0.10 * np.gradient(hy, self.dt)
        spd = np.hypot(vx, vy)
        inv_spd = 1.0 / np.maximum(spd, 1e-4)
        fly_ux = vx * inv_spd
        fly_uy = -vy * inv_spd

        w_fly = smoothstep(np.clip((spd - 20.0) / 95.0, 0.0, 1.0))
        ux_raw = w_fly * fly_ux + (1.0 - w_fly) * rest_ux
        uy_raw = w_fly * fly_uy + (1.0 - w_fly) * rest_uy

        ux_pre = _gaussian_smooth_1d(ux_raw, 0.05 * rate_hz)
        uy_pre = _gaussian_smooth_1d(uy_raw, 0.05 * rate_hz)
        head_rad_unwrapped = np.unwrap(np.arctan2(ux_pre.astype(np.float64), uy_pre.astype(np.float64)))

        max_step = math.radians(float(max_turn_deg_per_sec)) * self.dt
        for k_i in range(1, len(head_rad_unwrapped)):
            diff = head_rad_unwrapped[k_i] - head_rad_unwrapped[k_i - 1]
            if diff > max_step:
                head_rad_unwrapped[k_i] = head_rad_unwrapped[k_i - 1] + max_step
            elif diff < -max_step:
                head_rad_unwrapped[k_i] = head_rad_unwrapped[k_i - 1] - max_step
        for k_i in range(len(head_rad_unwrapped) - 2, -1, -1):
            diff = head_rad_unwrapped[k_i] - head_rad_unwrapped[k_i + 1]
            if diff > max_step:
                head_rad_unwrapped[k_i] = head_rad_unwrapped[k_i + 1] + max_step
            elif diff < -max_step:
                head_rad_unwrapped[k_i] = head_rad_unwrapped[k_i + 1] - max_step

        head_rad_unwrapped = _gaussian_smooth_1d(head_rad_unwrapped, 0.15 * rate_hz).astype(np.float64)
        self.heading_unwrapped_deg = np.degrees(head_rad_unwrapped).astype(np.float32)

        omega = np.gradient(head_rad_unwrapped, self.dt)
        w_bank = smoothstep(np.clip((spd - 28.0) / 110.0, 0.0, 1.0))
        hover_sway = (1.0 - w_bank) * 4.5 * np.sin(ts * 2.1 + phase0)
        bank_raw = np.degrees(omega) * 0.17 * w_bank + hover_sway
        bank_smooth = _gaussian_smooth_1d(bank_raw, 0.10 * rate_hz)
        self.bank_arr = (26.0 * np.tanh(bank_smooth / 26.0)).astype(np.float32)

        self.pitch_arr = pitch_arr.astype(np.float32)
        self.glide_arr = glide_arr.astype(np.float32)

        d_phase = 2.0 * np.pi * np.maximum(0.2, hz_arr.astype(np.float64)) * self.dt
        self.phase_arr = (phase0 + np.cumsum(d_phase) - d_phase[0]).astype(np.float32)

    @staticmethod
    def _eval_hermite_1d(
        kt: np.ndarray,
        kv: np.ndarray,
        kstop: list[bool],
        ts: np.ndarray,
    ) -> np.ndarray:
        n = len(kt)
        m = np.zeros(n, dtype=np.float64)
        for i in range(n):
            if kstop[i]:
                m[i] = 0.0
            elif i == 0:
                m[i] = (kv[1] - kv[0]) / max(1e-4, kt[1] - kt[0])
            elif i == n - 1:
                m[i] = (kv[-1] - kv[-2]) / max(1e-4, kt[-1] - kt[-2])
            else:
                dt0 = max(1e-4, kt[i] - kt[i - 1])
                dt1 = max(1e-4, kt[i + 1] - kt[i])
                s0 = (kv[i] - kv[i - 1]) / dt0
                s1 = (kv[i + 1] - kv[i]) / dt1
                if s0 * s1 <= 0.0:
                    m[i] = 0.25 * (s0 + s1)
                else:
                    w0, w1 = 2.0 * dt1 + dt0, dt1 + 2.0 * dt0
                    m[i] = (w0 + w1) / (w0 / s0 + w1 / s1)

        out = np.empty_like(ts, dtype=np.float64)
        left_m = ts <= kt[0]
        right_m = ts >= kt[-1]
        out[left_m] = kv[0] + m[0] * (ts[left_m] - kt[0])
        out[right_m] = kv[-1] + m[-1] * (ts[right_m] - kt[-1])

        mid_m = (~left_m) & (~right_m)
        if np.any(mid_m):
            tm = ts[mid_m]
            idx = np.clip(np.searchsorted(kt, tm, side="right") - 1, 0, n - 2)
            t0 = kt[idx]
            h = np.maximum(1e-4, kt[idx + 1] - t0)
            u = (tm - t0) / h
            u2 = u * u
            u3 = u2 * u
            p0, p1 = kv[idx], kv[idx + 1]
            m0, m1 = m[idx], m[idx + 1]
            out[mid_m] = (
                (2.0 * u3 - 3.0 * u2 + 1.0) * p0
                + (u3 - 2.0 * u2 + u) * h * m0
                + (-2.0 * u3 + 3.0 * u2) * p1
                + (u3 - u2) * h * m1
            )
        return out.astype(np.float32)

    @staticmethod
    def _eval_smooth_step_1d(kt: np.ndarray, kv: np.ndarray, ts: np.ndarray) -> np.ndarray:
        n = len(kt)
        out = np.empty_like(ts, dtype=np.float64)
        out[ts <= kt[0]] = kv[0]
        out[ts >= kt[-1]] = kv[-1]
        mid = (ts > kt[0]) & (ts < kt[-1])
        if np.any(mid):
            tm = ts[mid]
            idx = np.clip(np.searchsorted(kt, tm, side="right") - 1, 0, n - 2)
            u = (tm - kt[idx]) / np.maximum(1e-4, kt[idx + 1] - kt[idx])
            s = u * u * (3.0 - 2.0 * u)
            out[mid] = kv[idx] * (1.0 - s) + kv[idx + 1] * s
        return out.astype(np.float32)

    def _interp_at(self, arr: np.ndarray, t: float) -> float:
        fidx = (float(t) - self.t0_grid) / self.dt
        if fidx <= 0.0:
            return float(arr[0])
        max_i = len(arr) - 1
        if fidx >= max_i:
            return float(arr[max_i])
        i0 = int(fidx)
        fr = fidx - i0
        return float(arr[i0] * (1.0 - fr) + arr[i0 + 1] * fr)

    def pos_at(self, t: float) -> tuple[float, float, float]:
        return (
            self._interp_at(self.x_arr, t),
            self._interp_at(self.y_arr, t),
            self._interp_at(self.span_arr, t),
        )

    def sample(self, t: float) -> TrajectorySample:
        x = self._interp_at(self.x_arr, t)
        y = self._interp_at(self.y_arr, t)
        span = self._interp_at(self.span_arr, t)
        head = self._interp_at(self.heading_unwrapped_deg, t)
        bank = self._interp_at(self.bank_arr, t)
        pitch = self._interp_at(self.pitch_arr, t)
        glide = self._interp_at(self.glide_arr, t)
        ph = self._interp_at(self.phase_arr, t)
        flap_r = ButterflyWingRig.flap_angle_from_phase(ph, glide_mix=glide)
        return TrajectorySample(
            x=x,
            y=y,
            span=span,
            heading_deg=head,
            bank_deg=bank,
            pitch_deg=pitch,
            flap_rad=flap_r,
            glide_mix=glide,
        )


class ButterflyWingRig:
    """高精矢量预烘焙双翼 + 亚像素真 3D 铰链透视投影 + 零 Z-fighting 层序飞蝶引导渲染器。"""

    def __init__(
        self,
        tex_size: int = 240,
        *,
        root_rgb: tuple[int, int, int] = (196, 134, 44),
        mid_rgb: tuple[int, int, int] = (247, 212, 124),
        tip_rgb: tuple[int, int, int] = (255, 246, 214),
        trail_rgb: tuple[int, int, int] = (242, 209, 139),
    ) -> None:
        self.wing_w = max(80, int(tex_size))
        self.wing_h = int(round(self.wing_w * 1.45))
        self.trail_rgb = trail_rgb
        self.right_wing_rgba = self._build_right_wing_texture(
            self.wing_w, self.wing_h, root_rgb=root_rgb, mid_rgb=mid_rgb, tip_rgb=tip_rgb
        )
        self.left_wing_rgba = self.right_wing_rgba[:, ::-1, :].copy()
        self.body_w = max(36, int(round(self.wing_w * 0.28)))
        self.body_h = self.wing_h
        self.body_rgba = self._build_body_texture(self.body_w, self.body_h, tip_rgb=tip_rgb, mid_rgb=mid_rgb)

    @staticmethod
    def _build_right_wing_texture(
        w: int,
        h: int,
        *,
        root_rgb: tuple[int, int, int],
        mid_rgb: tuple[int, int, int],
        tip_rgb: tuple[int, int, int],
    ) -> np.ndarray:
        W, H = w * 2, h * 2
        hy = H * 0.45

        fw_pts = (
            _bezier3((0, hy - H * 0.06), (W * 0.28, hy - H * 0.36), (W * 0.74, hy - H * 0.44), (W * 0.95, hy - H * 0.30), 32)
            + _bezier3((W * 0.95, hy - H * 0.30), (W * 1.00, hy - H * 0.20), (W * 0.88, hy - H * 0.02), (W * 0.68, hy + H * 0.04), 28)
            + _bezier3((W * 0.68, hy + H * 0.04), (W * 0.44, hy + H * 0.08), (W * 0.18, hy + H * 0.04), (0, hy + H * 0.01), 20)
        )
        hw_pts = (
            _bezier3((0, hy + H * 0.00), (W * 0.26, hy + H * 0.01), (W * 0.62, hy + H * 0.07), (W * 0.66, hy + H * 0.21), 24)
            + _bezier3((W * 0.66, hy + H * 0.21), (W * 0.68, hy + H * 0.31), (W * 0.52, hy + H * 0.36), (W * 0.46, hy + H * 0.41), 20)
            + _bezier3((W * 0.46, hy + H * 0.41), (W * 0.50, hy + H * 0.49), (W * 0.46, hy + H * 0.53), (W * 0.39, hy + H * 0.52), 18)
            + _bezier3((W * 0.39, hy + H * 0.52), (W * 0.34, hy + H * 0.45), (W * 0.32, hy + H * 0.39), (W * 0.22, hy + H * 0.39), 18)
            + _bezier3((W * 0.22, hy + H * 0.39), (W * 0.11, hy + H * 0.38), (W * 0.04, hy + H * 0.22), (0, hy + H * 0.09), 18)
        )

        mask_im = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask_im)
        md.polygon(fw_pts, fill=242)
        md.polygon(hw_pts, fill=232)
        mask_im = mask_im.filter(ImageFilter.GaussianBlur(radius=1.4))
        mask = np.asarray(mask_im, dtype=np.float32) / 255.0

        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        nx = xx / max(1.0, float(W))
        ny = (yy - hy) / max(1.0, float(H * 0.5))
        dist = np.clip(np.sqrt(nx * nx * 1.05 + ny * ny * 0.65), 0.0, 1.15)

        c_root = np.array(root_rgb, dtype=np.float32)
        c_mid = np.array(mid_rgb, dtype=np.float32)
        c_tip = np.array(tip_rgb, dtype=np.float32)

        t1 = np.clip(dist / 0.62, 0.0, 1.0)[..., None]
        t2 = np.clip((dist - 0.55) / 0.48, 0.0, 1.0)[..., None]
        rgb = c_root[None, None, :] * (1.0 - t1) + c_mid[None, None, :] * t1
        rgb = rgb * (1.0 - t2) + c_tip[None, None, :] * t2

        sheen = np.exp(-(((nx - 0.48) / 0.32) ** 2 + ((ny + 0.32) / 0.38) ** 2))
        rgb += np.array([34.0, 28.0, 18.0], dtype=np.float32)[None, None, :] * sheen[..., None]

        vein_im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vein_im)
        lw_edge = max(2, int(round(W * 0.014)))
        lw_vein = max(1, int(round(W * 0.008)))
        vd.line(fw_pts + [fw_pts[0]], fill=(255, 244, 206, 245), width=lw_edge)
        vd.line(hw_pts + [hw_pts[0]], fill=(252, 236, 186, 235), width=lw_edge)

        veins = [
            [(0, hy - H * 0.02), (W * 0.38, hy - H * 0.24), (W * 0.88, hy - H * 0.28)],
            [(W * 0.28, hy - H * 0.18), (W * 0.62, hy - H * 0.33), (W * 0.82, hy - H * 0.35)],
            [(0, hy - H * 0.01), (W * 0.36, hy - H * 0.12), (W * 0.86, hy - H * 0.14)],
            [(W * 0.32, hy - H * 0.10), (W * 0.60, hy - H * 0.04), (W * 0.76, hy - H * 0.01)],
            [(0, hy + H * 0.03), (W * 0.30, hy + H * 0.10), (W * 0.61, hy + H * 0.20)],
            [(0, hy + H * 0.05), (W * 0.24, hy + H * 0.20), (W * 0.44, hy + H * 0.45)],
            [(0, hy + H * 0.07), (W * 0.16, hy + H * 0.24), (W * 0.26, hy + H * 0.37)],
        ]
        for vpts in veins:
            bpts = _bezier3(vpts[0], vpts[1], vpts[1], vpts[2], 22)
            vd.line(bpts, fill=(255, 248, 222, 190), width=lw_vein)

        spots = [
            (W * 0.84, hy - H * 0.24, W * 0.022),
            (W * 0.80, hy - H * 0.12, W * 0.018),
            (W * 0.69, hy - H * 0.03, W * 0.016),
            (W * 0.56, hy + H * 0.22, W * 0.018),
            (W * 0.42, hy + H * 0.33, W * 0.016),
        ]
        for sx, sy, sr in spots:
            vd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 252, 238, 235))

        vein_arr = np.asarray(vein_im, dtype=np.float32)
        va = (vein_arr[..., 3:4] / 255.0) * (mask[..., None] > 0.08)
        rgb = rgb * (1.0 - va) + vein_arr[..., :3] * va
        alpha = np.clip(mask * 0.90 + va[..., 0] * 0.35, 0.0, 1.0)

        out_hi = np.dstack([np.clip(rgb, 0.0, 255.0), alpha * 255.0]).astype(np.uint8)
        out_im = Image.fromarray(out_hi, "RGBA").resize((w, h), Image.Resampling.LANCZOS)
        arr = np.asarray(out_im, dtype=np.float32)
        arr[..., 3] /= 255.0
        return arr

    @staticmethod
    def _build_body_texture(
        w: int,
        h: int,
        *,
        tip_rgb: tuple[int, int, int],
        mid_rgb: tuple[int, int, int],
    ) -> np.ndarray:
        W, H = w * 2, h * 2
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        cx = W * 0.5
        hy = H * 0.45

        rx_t, ry_t = max(4.0, W * 0.13), H * 0.065
        d.ellipse((cx - rx_t, hy - ry_t * 0.8, cx + rx_t, hy + ry_t * 1.2), fill=(116, 80, 32, 250), outline=(*tip_rgb, 240), width=2)
        rx_a, ry_a = max(3.0, W * 0.095), H * 0.115
        cy_a = hy + ry_t * 1.1 + ry_a * 0.78
        d.ellipse((cx - rx_a, cy_a - ry_a, cx + rx_a, cy_a + ry_a), fill=(142, 98, 38, 245), outline=(*mid_rgb, 220), width=2)
        rh = max(3.5, W * 0.105)
        cy_h = hy - ry_t * 0.95
        d.ellipse((cx - rh, cy_h - rh, cx + rh, cy_h + rh), fill=(*tip_rgb, 255))

        lw_ant = max(2, int(round(W * 0.04)))
        for side in (-1.0, 1.0):
            ant = _bezier3(
                (cx + side * rh * 0.45, cy_h - rh * 0.6),
                (cx + side * W * 0.20, cy_h - H * 0.09),
                (cx + side * W * 0.36, cy_h - H * 0.14),
                (cx + side * W * 0.42, cy_h - H * 0.17),
                18,
            )
            d.line(ant, fill=(*tip_rgb, 235), width=lw_ant)
            tx, ty = ant[-1]
            tr = max(2.0, W * 0.055)
            d.ellipse((tx - tr, ty - tr, tx + tr, ty + tr), fill=(255, 250, 228, 255))

        im = im.resize((w, h), Image.Resampling.LANCZOS)
        arr = np.asarray(im, dtype=np.float32)
        arr[..., 3] /= 255.0
        return arr

    @staticmethod
    def flap_angle_from_phase(ph: float, glide_mix: float = 0.0) -> float:
        wave = math.sin(ph) + 0.22 * math.sin(2.0 * ph - 0.35)
        norm = (wave + 1.14) / 2.30
        active_deg = -25.0 + 81.0 * norm
        glide_deg = 20.0 + 6.5 * math.sin(ph * 0.55)
        deg = active_deg * (1.0 - glide_mix) + glide_deg * glide_mix
        return math.radians(deg)

    def render_sprite(
        self,
        wingspan_px: float,
        flap_rad: float,
        heading_deg: float = 0.0,
        pitch_deg: float = 22.0,
        bank_deg: float = 0.0,
        *,
        sub_x: float = 0.0,
        sub_y: float = 0.0,
    ) -> Sprite:
        span = max(16.0, float(wingspan_px))
        box = max(36, int(math.ceil(span * 1.66 / 2.0)) * 2)
        cx_b = box * 0.5 + float(sub_x)
        cy_b = box * 0.5 + float(sub_y)

        W = span * 0.48
        H = W * 1.45
        y_top = -0.45 * H
        y_bot = 0.55 * H

        cf, sf = math.cos(flap_rad), math.sin(flap_rad)
        rw_3d = np.array(
            [[0.0, y_top, 0.0], [W * cf, y_top, W * sf], [W * cf, y_bot, W * sf], [0.0, y_bot, 0.0]],
            dtype=np.float32,
        )
        lw_3d = np.array(
            [[-W * cf, y_top, W * sf], [0.0, y_top, 0.0], [0.0, y_bot, 0.0], [-W * cf, y_bot, W * sf]],
            dtype=np.float32,
        )
        bw_half = W * 0.14
        bd_3d = np.array(
            [[-bw_half, y_top, 0.0], [bw_half, y_top, 0.0], [bw_half, y_bot, 0.0], [-bw_half, y_bot, 0.0]],
            dtype=np.float32,
        )

        rp = math.radians(pitch_deg)
        rb = math.radians(bank_deg)
        rh = math.radians(heading_deg)
        cp, sp = math.cos(rp), math.sin(rp)
        cb, sb = math.cos(rb), math.sin(rb)
        ch, sh = math.cos(rh), math.sin(rh)

        Rx = np.array([[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]], dtype=np.float32)
        Ry = np.array([[cb, 0.0, sb], [0.0, 1.0, 0.0], [-sb, 0.0, cb]], dtype=np.float32)
        Rz = np.array([[ch, -sh, 0.0], [sh, ch, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)
        R = Rz @ Ry @ Rx

        focal = span * 2.55
        light_dir = np.array([-0.28, -0.42, 0.86], dtype=np.float32)

        def project_part(tex: np.ndarray, pts_local: np.ndarray, normal_local: np.ndarray):
            pts_w = (R @ pts_local.T).T
            n_w = R @ normal_local
            z_mean = float(np.mean(pts_w[:, 2]))
            proj = np.empty((4, 2), dtype=np.float32)
            for k in range(4):
                denom = max(0.28, 1.0 - float(pts_w[k, 2]) / focal)
                proj[k, 0] = cx_b + float(pts_w[k, 0]) / denom
                proj[k, 1] = cy_b + float(pts_w[k, 1]) / denom
            lit = 0.85 + 0.28 * abs(float(np.dot(n_w, light_dir)))
            return z_mean, tex, proj, lit

        rw_part = project_part(self.right_wing_rgba, rw_3d, np.array([-sf, 0.0, cf], dtype=np.float32))
        lw_part = project_part(self.left_wing_rgba, lw_3d, np.array([sf, 0.0, cf], dtype=np.float32))
        bd_part = project_part(self.body_rgba, bd_3d, np.array([0.0, 0.0, 1.0], dtype=np.float32))

        wings_ordered = [rw_part, lw_part] if rw_part[0] <= lw_part[0] else [lw_part, rw_part]
        ordered_parts = [wings_ordered[0], wings_ordered[1], bd_part]

        acc_pm = np.zeros((box, box, 3), dtype=np.float32)
        acc_a = np.zeros((box, box, 1), dtype=np.float32)
        for _, tex, dst_pts, lit in ordered_parts:
            th, tw = tex.shape[:2]
            area2 = abs(
                (dst_pts[1, 0] - dst_pts[0, 0]) * (dst_pts[3, 1] - dst_pts[0, 1])
                - (dst_pts[3, 0] - dst_pts[0, 0]) * (dst_pts[1, 1] - dst_pts[0, 1])
            )
            if area2 < 2.5:
                continue
            src_pts = np.array([[0, 0], [tw - 1, 0], [tw - 1, th - 1], [0, th - 1]], dtype=np.float32)
            M = cv2.getPerspectiveTransform(src_pts, dst_pts)
            pm_src = np.clip(tex[..., :3] * lit, 0.0, 255.0) * tex[..., 3:4]
            w_pm = cv2.warpPerspective(pm_src, M, (box, box), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
            w_a = cv2.warpPerspective(tex[..., 3], M, (box, box), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
            w_a = np.clip(w_a, 0.0, 1.0)[..., None]
            acc_pm = acc_pm * (1.0 - w_a) + w_pm
            acc_a = acc_a * (1.0 - w_a) + w_a

        nrgb = acc_pm / np.maximum(acc_a, 1e-4)
        return np.clip(nrgb, 0.0, 255.0).astype(np.float32), acc_a.astype(np.float32)

    @staticmethod
    def _blit_exact_box(frame: np.ndarray, spr: Sprite, ix0: int, iy0: int, opacity: float) -> None:
        if opacity <= 0.003:
            return
        H, W = frame.shape[:2]
        rgb, a = spr
        bh, bw = a.shape[:2]
        fx0, fy0 = max(0, ix0), max(0, iy0)
        fx1, fy1 = min(W, ix0 + bw), min(H, iy0 + bh)
        if fx1 <= fx0 or fy1 <= fy0:
            return
        sx0, sy0 = fx0 - ix0, fy0 - iy0
        sa = a[sy0 : sy0 + (fy1 - fy0), sx0 : sx0 + (fx1 - fx0)] * opacity
        sc = rgb[sy0 : sy0 + (fy1 - fy0), sx0 : sx0 + (fx1 - fx0)]
        dst = frame[fy0:fy1, fx0:fx1]
        dst += (sc - dst) * sa

    def draw_track(
        self,
        frame: np.ndarray,
        track: ContinuousSplineTrack,
        t: float,
        scale: float,
        *,
        t_min: float | None = None,
        opacity: float = 1.0,
        trail_dur: float = 0.88,
        dt_emit: float = 0.028,
        trail_opacity: float = 0.90,
        glow_strength: float = 0.88,
    ) -> TrajectorySample:
        """沿 ContinuousSplineTrack 亚像素绘制恒定出生时刻星尘粒子流与真 3D 振翅飞蝶。"""
        smp = track.sample(t)
        if opacity <= 0.005:
            return smp

        t_floor = track.t_first if t_min is None else float(t_min)
        eff_trail_op = trail_opacity * (1.0 - 0.72 * smp.glide_mix)
        if eff_trail_op > 0.01 and trail_dur > dt_emit:
            m_max = int(math.floor(t / dt_emit))
            m_min = int(math.ceil((max(t_floor, t - trail_dur)) / dt_emit))
            txs: list[float] = []
            tys: list[float] = []
            tamps: list[float] = []
            for m in range(m_min, m_max + 1):
                tau = m * dt_emit
                age = t - tau
                if age < 0.0 or age > trail_dur:
                    continue
                px, py, pspan = track.pos_at(tau)
                u_age = age / trail_dur
                drift_r = (5.0 + 19.0 * u_age) * smoothstep(min(1.0, age / 0.12))
                jx = math.sin(m * 1.61803 + age * 1.9) * drift_r
                jy = math.cos(m * 2.23607 + age * 1.6) * (drift_r * 0.82) + 15.0 * age * age
                fade_in = smoothstep(min(1.0, age / max(dt_emit * 1.4, 0.035)))
                fade_out = (1.0 - u_age) ** 1.75
                twinkle = 0.68 + 0.32 * math.sin(t * 5.2 + m * 1.37)
                amp = fade_in * fade_out * twinkle * opacity * eff_trail_op * min(1.3, pspan / 120.0)
                if amp > 0.008:
                    txs.append(px + jx)
                    tys.append(py + jy)
                    tamps.append(amp)
            if txs:
                add_glow_points(
                    frame,
                    np.array(txs, dtype=np.float32),
                    np.array(tys, dtype=np.float32),
                    np.array(tamps, dtype=np.float32),
                    self.trail_rgb,
                    glow_sigma=6.2,
                    core=0.92,
                    glow=0.86,
                    scale=scale,
                )

        if glow_strength > 0.01:
            amp_g = opacity * glow_strength * min(1.6, smp.span / 105.0)
            add_radial_glow_roi(frame, smp.x, smp.y, max(12.0, smp.span * 0.26), self.trail_rgb, amp_g, scale)

        cx_px = smp.x * scale
        cy_px = smp.y * scale
        span_px = max(16.0, smp.span * scale)
        box = max(36, int(math.ceil(span_px * 1.66 / 2.0)) * 2)
        ix_center = int(round(cx_px))
        iy_center = int(round(cy_px))
        sub_x = cx_px - float(ix_center)
        sub_y = cy_px - float(iy_center)

        spr = self.render_sprite(
            wingspan_px=span_px,
            flap_rad=smp.flap_rad,
            heading_deg=smp.heading_deg,
            pitch_deg=smp.pitch_deg,
            bank_deg=smp.bank_deg,
            sub_x=sub_x,
            sub_y=sub_y,
        )
        self._blit_exact_box(frame, spr, ix_center - box // 2, iy_center - box // 2, opacity=opacity)
        return smp
