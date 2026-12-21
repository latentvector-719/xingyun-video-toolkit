# -*- coding: utf-8 -*-
"""通用视频/图像角标与残留文字修复基础库（tools.lib.inpaint）。

提供两类基于 OpenCV 的轻量修复算法：
1. `inpaint_bright_strokes`：局部中值滤波差分检测亮色笔触掩膜 + Telea 修复（`cv2.INPAINT_TELEA`），
   适用于清理暗底舞台/海报角落的半透明角标或残留硬字，保留周围灯光渐变。
2. `WatermarkCleaner`：对静态半透明角标采样多帧暗场估计 Alpha 模板，执行逆向 Alpha 合成还原 +
   边缘膨胀 Telea 修复，适用于 1080p/4K 视频固定角标批量清理。
"""
from __future__ import annotations

import cv2
import numpy as np


def inpaint_bright_strokes(
    frame: np.ndarray,
    roi: tuple[int, int, int, int],
    *,
    diff_thresh: float = 5.0,
    median_ksize: int = 31,
    dilate_ksize: int = 5,
    radius: float = 5.0,
    in_place: bool = False,
) -> np.ndarray:
    """对指定 ROI=(y0, y1, x0, x1) 执行局部中值差分亮笔触检测与 Telea 修复。"""
    out = frame if in_place else frame.copy()
    h, w = out.shape[:2]
    y0, y1, x0, x1 = roi
    y0, y1 = max(0, int(y0)), min(h, int(y1))
    x0, x1 = max(0, int(x0)), min(w, int(x1))
    if y1 <= y0 or x1 <= x0:
        return out

    patch = out[y0:y1, x0:x1]
    k = int(median_ksize)
    if k % 2 == 0:
        k += 1
    k = max(3, min(k, min(patch.shape[0], patch.shape[1]) | 1))
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).astype(np.float32)
    bg_est = cv2.cvtColor(cv2.medianBlur(patch, k), cv2.COLOR_BGR2GRAY).astype(np.float32)
    mask = ((gray - bg_est) > float(diff_thresh)).astype(np.uint8) * 255
    if dilate_ksize > 1:
        mask = cv2.dilate(mask, np.ones((int(dilate_ksize), int(dilate_ksize)), np.uint8), iterations=1)
    if mask.any():
        out[y0:y1, x0:x1] = cv2.inpaint(patch, mask, float(radius), cv2.INPAINT_TELEA)
    return out


class WatermarkCleaner:
    """基于暗场采样模板的静态半透明角标逆向合成与 Telea 边缘修复器。"""

    def __init__(
        self,
        video_path: str,
        roi: tuple[int, int, int, int] = (70, 250, 1540, 1860),
        sample_times_ms: tuple[float, ...] = (100.0, 150.0, 200.0, 250.0, 300.0),
    ) -> None:
        self.roi = roi
        y0, y1, x0, x1 = roi
        cap = cv2.VideoCapture(video_path)
        acc = []
        for ms in sample_times_ms:
            cap.set(cv2.CAP_PROP_POS_MSEC, float(ms))
            ok, fb = cap.read()
            if ok and fb is not None and fb.shape[0] >= y1 and fb.shape[1] >= x1:
                acc.append(fb[y0:y1, x0:x1].astype(np.float32))
        cap.release()
        self.enabled = bool(acc)
        if not self.enabled:
            return
        self.tmpl = np.mean(acc, axis=0)
        self.al = np.clip(self.tmpl / 255.0, 0.0, 0.90)
        gray_al = self.al.max(axis=2)
        edge = ((gray_al > 0.015) & (gray_al < 0.46)).astype(np.uint8) * 255
        self.edge_mask = cv2.dilate(edge, np.ones((3, 3), np.uint8), iterations=1)

    def clean(self, frame: np.ndarray, *, in_place: bool = False) -> np.ndarray:
        """执行逆向 Alpha 合成还原并对半透明边缘掩膜执行 Telea 修复。"""
        if not self.enabled:
            return frame if in_place else frame.copy()
        out = frame if in_place else frame.copy()
        y0, y1, x0, x1 = self.roi
        if out.shape[0] < y1 or out.shape[1] < x1:
            return out
        patch = out[y0:y1, x0:x1].astype(np.float32)
        rest = np.clip((patch - self.tmpl) / np.maximum(1.0 - self.al, 0.1), 0.0, 255.0).astype(np.uint8)
        out[y0:y1, x0:x1] = cv2.inpaint(rest, self.edge_mask, 3.0, cv2.INPAINT_TELEA)
        return out
