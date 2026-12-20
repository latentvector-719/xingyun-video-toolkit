# -*- coding: utf-8 -*-
"""演唱会大屏风格「三行交错胶片轮播 + 转盘旋转换图」歌曲封面背景墙。

特性：
  - 3 行胶片条带：第 1 行向右、第 2 行向左、第 3 行向右持续无缝滑动；
  - 胶片视觉：上下深色胶片边带 + 均匀圆角齿孔（sprocket holes）+ 帧间暗缝 + 柔和舞台电影色调；
  - 每一格显示不同的歌曲/专辑封面，充分利用全部曲库封面轮播，绝不整屏重复同一张；
  - 每隔 `switch_interval`（默认 6.0 秒）触发一次「转盘式旋转切换」：以画面中心为轴顺时针扫过，
    每个胶片画框随转盘波浪依次做 3D 180° 翻转，丝滑切换为全新一组歌曲封面；
  - 仅按全局时间戳 `t` 确定性计算位置与封面索引，天然支持多进程分段/分块并行渲染且帧级无缝衔接；
  - 单格封面惰性加载 + LRU 缓存，每个并行工作进程只加载本段用到的封面，内存极低、速度极快。
"""
from __future__ import annotations

import json
import math
import os
from collections import OrderedDict

import cv2
import numpy as np
from PIL import Image

from .incremental import file_fingerprint

_IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def list_cover_images(covers_dir: str) -> list[str]:
    """返回封面目录下按顺序排列的封面图片路径列表。"""
    if not covers_dir or not os.path.isdir(covers_dir):
        return []
    manifest_path = os.path.join(covers_dir, "manifest.json")
    paths: list[str] = []
    if os.path.isfile(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data:
                fn = item.get("file")
                if fn:
                    p = os.path.join(covers_dir, fn)
                    if os.path.isfile(p):
                        paths.append(p)
        except Exception:
            paths = []
    if not paths:
        for fn in sorted(os.listdir(covers_dir)):
            if fn.lower().endswith(_IMG_EXTS):
                paths.append(os.path.join(covers_dir, fn))
    return paths


def covers_dir_fingerprint(covers_dir: str) -> dict:
    """为增量缓存生成封面目录指纹。"""
    paths = list_cover_images(covers_dir)
    if not paths:
        return {"dir": covers_dir, "count": 0}
    manifest_path = os.path.join(covers_dir, "manifest.json")
    if os.path.isfile(manifest_path):
        return {"dir": os.path.basename(covers_dir), "count": len(paths), "manifest": file_fingerprint(manifest_path)}
    return {
        "dir": os.path.basename(covers_dir),
        "count": len(paths),
        "first": os.path.basename(paths[0]),
        "last": os.path.basename(paths[-1]),
    }


def _smoothstep_scalar(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


class CoverWallBackground:
    """三行交错胶片轮播（右 / 左 / 右）+ 周期性转盘式 3D 旋转换图背景墙。"""

    def __init__(
        self,
        cover_paths: list[str],
        width: int,
        height: int,
        scale: float = 1.0,
        *,
        rows: int = 3,
        row_dirs: tuple[int, ...] = (1, -1, 1),  # +1 往右，-1 往左
        scroll_speed_v: float = 58.0,
        switch_interval: float = 6.0,
        trans_duration: float = 1.35,
        brightness: float = 0.34,
        saturation: float = 0.80,
        blur_sigma_v: float = 1.0,
        vignette_strength: float = 0.42,
        max_cache: int = 160,
    ) -> None:
        if not cover_paths:
            raise ValueError("CoverWallBackground requires at least one cover image")
        self.cover_paths = list(cover_paths)
        self.width = int(width)
        self.height = int(height)
        self.scale = float(scale)
        self.rows = max(1, int(rows))
        self.row_dirs = tuple(row_dirs[i % len(row_dirs)] for i in range(self.rows))
        self.scroll_speed = float(scroll_speed_v) * scale
        self.switch_interval = max(2.0, float(switch_interval))
        self.trans_duration = min(float(trans_duration), self.switch_interval * 0.45)
        self.hold_duration = self.switch_interval - self.trans_duration
        self.brightness = float(brightness)
        self.saturation = float(saturation)
        self.blur_sigma = max(0.0, float(blur_sigma_v) * scale)
        self.max_cache = max(32, int(max_cache))

        # 每行高度均分画面；上下留出胶片齿孔边框，中间为正方形歌曲封面窗口
        self.row_h = self.height // self.rows
        self.row_ys = [r * self.row_h for r in range(self.rows)]
        self.sprocket_h = max(8, int(round(self.row_h * 0.088)))
        self.inner_h = self.row_h - 2 * self.sprocket_h
        self.frame_gap = max(4, int(round(14 * scale)))
        self.inner_w = self.inner_h  # 正方形封面画幅
        self.cell_w = self.inner_w + self.frame_gap

        # 将全部封面按行交错分组，确保三行之间及同行相邻格均为不同封面
        self.row_pools: list[list[str]] = [[] for _ in range(self.rows)]
        for i, p in enumerate(self.cover_paths):
            self.row_pools[i % self.rows].append(p)
        for r in range(self.rows):
            if not self.row_pools[r]:
                self.row_pools[r] = list(self.cover_paths)

        # 每次换页时的封面步进：确保不小于单行最大可见格数，使相邻两次切换零重样，并尽量与池长互质以遍历全部封面
        vis_cols = int(math.ceil(self.width / self.cell_w)) + 1
        min_pool = min(len(p) for p in self.row_pools)
        stride = min(vis_cols, max(1, min_pool // 2))
        while stride < min_pool and math.gcd(stride, min_pool) != 1:
            stride += 1
        self.page_stride = stride if stride < min_pool else max(1, vis_cols)

        self._tile_cache: OrderedDict[str, np.ndarray] = OrderedDict()

        # 预渲染单条胶片底板（深炭灰胶片底 + 上下圆角齿孔 + 细微胶片边线），宽度 >= width + cell_w
        self._film_strip_bg = self._build_filmstrip_rail()

        # 舞台暗角 + 星夜底色 + 微冷紫胶片色温
        yy, xx = np.mgrid[0:self.height, 0:self.width].astype(np.float32)
        nx = (xx - self.width * 0.5) / (self.width * 0.5)
        ny = (yy - self.height * 0.5) / (self.height * 0.5)
        rad = np.sqrt(nx * nx * 0.85 + ny * ny)
        vig = np.clip(1.0 - vignette_strength * (rad ** 1.6), 0.36, 1.0)
        self._vignette = vig[..., None].astype(np.float32)
        self._night_floor = np.array([4.0, 3.0, 9.0], dtype=np.float32)
        self._stage_tint = np.array([0.96, 0.92, 1.05], dtype=np.float32)

        # 预计算极坐标角度场（用于转盘扫光弧）
        cx, cy = self.width * 0.5, self.height * 0.5
        ang = np.arctan2(yy - cy, xx - cx)  # -pi .. pi
        # 转为从 12 点方向顺时针 0..1
        self._angle_norm = ((ang + math.pi * 0.5) % (2.0 * math.pi)) / (2.0 * math.pi)
        self._rad_norm = rad
        self._beam_color = np.array([218.0, 195.0, 255.0], dtype=np.float32)

    def _build_filmstrip_rail(self) -> np.ndarray:
        """构建带上下齿孔的胶片条带底板，宽度 = width + cell_w，支持任意偏移切片。"""
        strip_w = self.width + self.cell_w * 2
        rail = np.full((self.row_h, strip_w, 3), (7.0, 6.0, 11.0), dtype=np.float32)
        # 胶片上下边带略深于画面窗口底色
        rail[: self.sprocket_h, :] = (11.0, 10.0, 16.0)
        rail[self.row_h - self.sprocket_h :, :] = (11.0, 10.0, 16.0)
        # 极细胶片边缘高光线
        rail[0:1, :] = (26.0, 22.0, 38.0)
        rail[self.row_h - 1 : self.row_h, :] = (22.0, 19.0, 32.0)
        rail[self.sprocket_h - 1 : self.sprocket_h, :] = (22.0, 19.0, 34.0)
        rail[self.row_h - self.sprocket_h : self.row_h - self.sprocket_h + 1, :] = (22.0, 19.0, 34.0)

        # 均匀排布 35mm 胶片齿孔（每格 cell_w 内排 5 个齿孔，保证跨格无缝周期）
        n_holes_per_cell = 5
        hole_pitch = self.cell_w / n_holes_per_cell
        hole_w = max(3, int(round(hole_pitch * 0.44)))
        hole_h = max(3, int(round(self.sprocket_h * 0.52)))
        hy_top = (self.sprocket_h - hole_h) // 2
        hy_bot = self.row_h - self.sprocket_h + (self.sprocket_h - hole_h) // 2
        hole_col = np.array([34.0, 30.0, 48.0], dtype=np.float32)

        n_total = int(math.ceil(strip_w / hole_pitch)) + 1
        for k in range(n_total):
            hx = int(round(k * hole_pitch + (hole_pitch - hole_w) * 0.5))
            hx1 = min(strip_w, hx + hole_w)
            if hx >= strip_w or hx1 <= hx:
                continue
            rail[hy_top : hy_top + hole_h, hx:hx1] = hole_col
            rail[hy_bot : hy_bot + hole_h, hx:hx1] = hole_col
            # 齿孔微亮上缘，增强胶片质感
            rail[hy_top : hy_top + 1, hx:hx1] = (48.0, 42.0, 66.0)
            rail[hy_bot : hy_bot + 1, hx:hx1] = (48.0, 42.0, 66.0)

        return rail

    def _get_tile(self, path: str) -> np.ndarray:
        if path in self._tile_cache:
            self._tile_cache.move_to_end(path)
            return self._tile_cache[path]

        im = Image.open(path).convert("RGB")
        side = min(im.width, im.height)
        left = (im.width - side) // 2
        top = (im.height - side) // 2
        im = im.crop((left, top, left + side, top + side))
        im = im.resize((self.inner_w, self.inner_h), Image.LANCZOS)
        arr = np.asarray(im, dtype=np.float32)

        if self.saturation < 0.999:
            luma = arr[..., 0:1] * 0.299 + arr[..., 1:2] * 0.587 + arr[..., 2:3] * 0.114
            arr = luma + (arr - luma) * self.saturation
        arr = arr * self._stage_tint * self.brightness
        if self.blur_sigma >= 0.4:
            arr = cv2.GaussianBlur(arr, (0, 0), self.blur_sigma)

        # 胶片画幅微暗内角框，模拟老式胶片片门质感
        b = max(1, int(round(2 * self.scale)))
        arr[:b, :] *= 0.65
        arr[-b:, :] *= 0.65
        arr[:, :b] *= 0.65
        arr[:, -b:] *= 0.65

        self._tile_cache[path] = arr
        while len(self._tile_cache) > self.max_cache:
            self._tile_cache.popitem(last=False)
        return arr

    def _cover_for(self, row: int, page: int, tile_idx: int) -> np.ndarray:
        pool = self.row_pools[row]
        idx = (tile_idx + page * self.page_stride) % len(pool)
        return self._get_tile(pool[idx])

    def _blit_tile(
        self,
        frame: np.ndarray,
        tile: np.ndarray,
        cx: float,
        y0: int,
        scale_x: float = 1.0,
        sheen: float = 0.0,
    ) -> None:
        """将单张封面画幅绘制到帧上，支持水平 3D 翻转缩放（scale_x）与微高光。"""
        draw_w = int(round(self.inner_w * scale_x))
        if draw_w <= 1:
            return
        x0 = int(round(cx - draw_w * 0.5))
        fx0 = max(0, x0)
        fx1 = min(self.width, x0 + draw_w)
        if fx1 <= fx0:
            return
        if draw_w == self.inner_w:
            src = tile
        else:
            src = cv2.resize(tile, (draw_w, self.inner_h), interpolation=cv2.INTER_LINEAR)
        sx0 = fx0 - x0
        sx1 = sx0 + (fx1 - fx0)
        patch = src[:, sx0:sx1]
        if sheen > 0.005:
            frame[y0 : y0 + self.inner_h, fx0:fx1] = patch + sheen * 42.0
        else:
            frame[y0 : y0 + self.inner_h, fx0:fx1] = patch

    def render(self, t: float) -> np.ndarray:
        """渲染全局时间 t（秒）对应的三行交错胶片背景帧（float32 RGB, 0..255）。"""
        t = max(0.0, float(t))
        page = int(math.floor(t / self.switch_interval))
        local_t = t - page * self.switch_interval

        in_trans = local_t >= self.hold_duration
        trans_u = min(max((local_t - self.hold_duration) / self.trans_duration, 0.0), 1.0) if in_trans else 0.0

        frame = np.full((self.height, self.width, 3), 5.0, dtype=np.float32)
        scr_cx = self.width * 0.5
        scr_cy = self.height * 0.5

        for r in range(self.rows):
            ry = self.row_ys[r]
            direction = self.row_dirs[r]  # +1 往右，-1 往左
            # 胶片滚动位移（像素，可正可负）
            shift = direction * t * self.scroll_speed
            # 胶片齿孔底板偏移（周期 = cell_w）
            rail_off = int(round((-shift) % self.cell_w))
            frame[ry : ry + self.row_h, : self.width] = self._film_strip_bg[:, rail_off : rail_off + self.width]

            # 计算可见范围内的胶片格索引
            first_idx = int(math.floor(-shift / self.cell_w)) - 1
            last_idx = int(math.ceil((self.width - shift) / self.cell_w)) + 1
            img_y0 = ry + self.sprocket_h
            tile_cy = ry + self.row_h * 0.5

            for tidx in range(first_idx, last_idx + 1):
                cell_x0 = tidx * self.cell_w + shift
                tile_cx = cell_x0 + self.cell_w * 0.5
                if tile_cx + self.inner_w * 0.5 <= 0 or tile_cx - self.inner_w * 0.5 >= self.width:
                    continue

                if not in_trans:
                    tile = self._cover_for(r, page, tidx)
                    self._blit_tile(frame, tile, tile_cx, img_y0, 1.0, 0.0)
                else:
                    # 转盘式顺时针波浪旋转切换：按格子相对画面中心的顺时针角度依次触发 3D 180° 翻转
                    ang = math.atan2(tile_cy - scr_cy, tile_cx - scr_cx)
                    ang_norm = ((ang + math.pi * 0.5) % (2.0 * math.pi)) / (2.0 * math.pi)
                    # 波浪扫过占 0.48，单格翻转占 0.52
                    lu = _smoothstep_scalar((trans_u - ang_norm * 0.48) / 0.52)
                    if lu <= 0.001:
                        tile = self._cover_for(r, page, tidx)
                        self._blit_tile(frame, tile, tile_cx, img_y0, 1.0, 0.0)
                    elif lu >= 0.999:
                        tile = self._cover_for(r, page + 1, tidx)
                        self._blit_tile(frame, tile, tile_cx, img_y0, 1.0, 0.0)
                    else:
                        # 前半段 0..0.5 旧封面水平旋缩，后半段 0.5..1.0 新封面旋展
                        cos_v = math.cos(math.pi * lu)
                        scale_x = abs(cos_v)
                        sheen = math.sin(math.pi * lu) * 0.55
                        tile = self._cover_for(r, page if lu < 0.5 else page + 1, tidx)
                        self._blit_tile(frame, tile, tile_cx, img_y0, scale_x, sheen)

        # 转盘旋转时的柔和环形光影扫过（低亮度，不抢前景字幕）
        if in_trans:
            sweep_ang = (trans_u * 1.15) % 1.0
            diff = np.abs(self._angle_norm - sweep_ang)
            diff = np.minimum(diff, 1.0 - diff)
            arc = np.exp(-((diff / 0.055) ** 2)) * math.sin(math.pi * trans_u) * np.clip(self._rad_norm * 1.1, 0.15, 1.0)
            frame += arc[..., None] * self._beam_color * 0.14

        frame *= self._vignette
        frame += self._night_floor
        return frame
