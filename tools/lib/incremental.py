# -*- coding: utf-8 -*-
"""通用分段增量渲染引擎（默认启用）。

核心思想：
  将长视频渲染任务按镜头/章节/时间段拆分为若干独立 SegmentSpec：
  - 每段根据自身参数、依赖文件指纹与代码版本号计算 SHA256 哈希；
  - 缓存于 `<output_dir>/.cache_<name>/segX.mp4` 与 `manifest.json`；
  - 再次渲染时自动跳过未变更段落，仅重渲变更段或 `--segments` 指定段；
  - 最后通过 FFmpeg concat `-c:v copy` 零重编码无损拼接并混音（1~2 秒完成）。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import ctypes
import hashlib
import json
import os
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from .ffmpeg_utils import concat_and_mux, get_ffmpeg, resolve_encoder


def file_fingerprint(path: str | None) -> dict[str, Any] | None:
    """提取依赖素材文件的轻量指纹（规范路径 + 大小 + mtime_ns），变更即自动触发重渲。"""
    if not path:
        return None
    if not os.path.exists(path):
        return {"path": path, "missing": True}
    st = os.stat(path)
    return {
        "path": os.path.abspath(path),
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
    }


def compute_segment_hash(name: str, payload: Any) -> str:
    """根据段落名与可 JSON 序列化指纹载荷计算 16 位 SHA256 哈希。"""
    raw = json.dumps({"name": name, "payload": payload}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def add_incremental_args(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """为任意渲染脚本添加统一的增量渲染、并行与硬件加速命令行参数。"""
    grp = parser.add_argument_group("增量渲染与加速选项（默认启用）")
    grp.add_argument(
        "--segments",
        default="",
        help="逗号分隔的段落名，仅强制重渲指定段（如 seg2,seg3），其余段复用缓存",
    )
    grp.add_argument(
        "--force",
        action="store_true",
        help="忽略缓存，强制全量重渲所有段落",
    )
    grp.add_argument(
        "--cache-dir",
        default="",
        help="自定义分段缓存目录（默认位于输出文件同级的 .cache_<输出名>/）",
    )
    grp.add_argument(
        "--workers",
        type=int,
        default=0,
        help="多进程并行渲染数（0=自动取 min(4, CPU核数//2)，设为 1 退回单进程）",
    )
    grp.add_argument(
        "--draft",
        action="store_true",
        help="极速审片模式（960x540 / 15fps，独立缓存不覆盖正式版缓存，数秒出预览）",
    )
    grp.add_argument(
        "--encoder",
        choices=["auto", "qsv", "libx264", "hevc", "hevc_qsv", "libx265"],
        default="auto",
        help="视频编码器：auto（优先 h264_qsv）、qsv、libx264、hevc（优先 hevc_qsv）、hevc_qsv、libx265",
    )
    return parser


def resolve_workers(workers: int | None = 0) -> int:
    """将 --workers 参数解析为实际并行进程数。"""
    if workers is not None and workers > 0:
        return int(workers)
    cpu = os.cpu_count() or 4
    return max(1, min(4, cpu // 2))


@dataclass
class RenderProfile:
    """统一的渲染配置（分辨率、帧率、缩放比例、编码器与并行度）。"""
    width: int = 1920
    height: int = 1080
    fps: int = 30
    scale: float = 1.0
    encoder: str = "libx264"
    workers: int = 1
    draft: bool = False


def build_render_profile(
    args: argparse.Namespace,
    *,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    draft_scale: float = 0.5,
    draft_fps: int = 15,
    ffmpeg_exe: str | None = None,
) -> RenderProfile:
    """从命令行参数构建 RenderProfile（自动处理 --draft / --encoder / --workers）。"""
    draft = bool(getattr(args, "draft", False))
    scale = draft_scale if draft else 1.0
    w = int(round(width * scale)) // 2 * 2
    h = int(round(height * scale)) // 2 * 2
    out_fps = draft_fps if draft else fps
    enc = resolve_encoder(getattr(args, "encoder", "auto"), ffmpeg_exe)
    workers = resolve_workers(getattr(args, "workers", 0))
    return RenderProfile(width=w, height=h, fps=out_fps, scale=scale, encoder=enc, workers=workers, draft=draft)


def parse_segments_arg(raw: str | None) -> list[str] | None:
    """将 `--segments seg2,seg3` 解析为段落名列表。"""
    if not raw:
        return None
    items = [s.strip() for s in raw.split(",") if s.strip()]
    return items or None


@dataclass
class SegmentSpec:
    """单个可增量缓存的视频渲染段落定义。

    - render_fn: 单进程回退渲染函数 `fn(seg_out_path)`
    - worker_fn / worker_args: 可选的顶层可 pickle 函数 `worker_fn(seg_out_path, *worker_args)`，
      供 Windows 多进程并行渲染使用。
    """
    name: str
    render_fn: Callable[[str], None] | None = None
    fingerprint: Any = field(default_factory=dict)
    worker_fn: Callable[..., None] | None = None
    worker_args: tuple[Any, ...] = ()


def _run_worker_entry(fn: Callable[..., None], seg_out_path: str, args: tuple[Any, ...]) -> float:
    ts = time.time()
    fn(seg_out_path, *args)
    return time.time() - ts


def _enable_win_vt() -> bool:
    """在 Windows 控制台启用 ANSI 虚拟终端转义序列，返回当前 stdout 是否支持原位刷新。"""
    if not sys.stdout.isatty():
        return False
    if os.name != "nt":
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
            return True
    except Exception:
        pass
    return True


def _fmt_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60:02d}:{s % 60:02d}"


class SegmentProgress:
    """单段/单任务帧级实时进度汇报器（配合 IncrementalRenderer 实现多核实时进度看板，亦支持独立脚本全环境使用）。"""

    def __init__(
        self,
        name_or_path: str,
        total_frames: int | float,
        *,
        interval_sec: float = 0.5,
        bar_width: int = 16,
        unit: str = "帧",
    ) -> None:
        self.name = os.path.splitext(os.path.basename(name_or_path))[0]
        self.total = max(1e-6, float(total_frames))
        self._is_int = isinstance(total_frames, int)
        self.unit = unit
        self.interval_sec = float(interval_sec)
        self.bar_width = int(bar_width)
        self.t0 = time.monotonic()
        self._last_t = 0.0
        self._last_log_t = 0.0
        self._is_tty = _enable_win_vt()
        self._prog_dir = os.environ.get("XINGYUN_PROGRESS_DIR", "")
        self._json_path = os.path.join(self._prog_dir, f"{self.name}.json") if self._prog_dir else ""
        if self._json_path:
            self._write_state(0.0, 0.0, 0.0)

    def _write_state(self, done: float, rate: float, rem: float) -> None:
        tmp = f"{self._json_path}.{os.getpid()}.tmp"
        payload = json.dumps(
            {
                "name": self.name,
                "pid": os.getpid(),
                "done": int(done) if self._is_int else round(done, 2),
                "total": int(self.total) if self._is_int else round(self.total, 2),
                "fps": rate,
                "rem": rem,
                "unit": self.unit,
            }
        )
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp, self._json_path)
        except OSError:
            pass

    def update(self, done_frames: int | float) -> None:
        now = time.monotonic()
        done = min(float(done_frames), self.total)
        is_last = done >= self.total - 1e-6
        if not is_last and (now - self._last_t) < self.interval_sec:
            return
        self._last_t = now
        elapsed = max(1e-3, now - self.t0)
        rate = done / elapsed
        rem = max(0.0, (self.total - done) / max(1e-3, rate))

        if self._json_path:
            self._write_state(done, rate, rem)
            return

        # 独立调用（未托管在 IncrementalRenderer 看板下）
        pct = min(1.0, done / self.total)
        filled = int(round(pct * self.bar_width))
        bar = "█" * filled + "░" * (self.bar_width - filled)
        if self._is_int:
            cnt_str = f"{int(done)}/{int(self.total)} {self.unit}"
            rate_str = f"{rate:4.1f} fps" if self.unit == "帧" else f"{rate:4.1f} {self.unit}/s"
        else:
            cnt_str = f"{done:.1f}/{self.total:.1f}{self.unit}"
            rate_str = f"{rate:4.2f}x"
        line = (
            f"  · {self.name:<12s} [{bar}] {pct * 100:5.1f}% "
            f"({cnt_str} | {rate_str} | 剩 ~{_fmt_mmss(rem)})"
        )
        if self._is_tty:
            end = "\n" if is_last else ""
            sys.stdout.write(f"\r{line}   {end}")
            sys.stdout.flush()
        else:
            non_tty_interval = float(os.environ.get("XINGYUN_PROGRESS_INTERVAL", "2.0"))
            if is_last or (now - self._last_log_t) >= non_tty_interval:
                self._last_log_t = now
                print(line, flush=True)


class _LiveProgressBoard:
    """父进程多核实时进度看板（TTY 下 ANSI 原位多行刷新；非 TTY 环境下定期输出无转义码多核进度快照）。"""

    def __init__(
        self,
        prog_dir: str,
        total_segs: int,
        cached_segs: int,
        seg_order: list[str],
        num_workers: int = 1,
    ) -> None:
        self.prog_dir = prog_dir
        self.total_segs = max(1, total_segs)
        self.cached_segs = cached_segs
        self.done_segs = cached_segs
        self.rendered_now = 0
        self.num_workers = max(1, int(num_workers))
        self.seg_order = {name: i for i, name in enumerate(seg_order)}
        self.t_start = time.monotonic()
        self._is_tty = _enable_win_vt()
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._drawn_lines = 0
        self._thread: threading.Thread | None = None
        self._pid_slot: dict[int, int] = {}
        self._last_plain_sig: tuple[Any, ...] | None = None
        self._last_plain_t = 0.0

    def _slot_for_pid(self, pid: int | None) -> int:
        if not pid:
            return 1
        if pid not in self._pid_slot:
            self._pid_slot[pid] = len(self._pid_slot) + 1
        return self._pid_slot[pid]

    def start(self) -> None:
        if self._is_tty:
            with self._lock:
                self._draw_locked()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
        with self._lock:
            self._clear_locked()

    def _read_active(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        try:
            files = os.listdir(self.prog_dir)
        except OSError:
            return items
        for fn in files:
            if not fn.endswith(".json"):
                continue
            p = os.path.join(self.prog_dir, fn)
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and "name" in data:
                    items.append(data)
            except Exception:
                continue
        items.sort(key=lambda d: (self._slot_for_pid(d.get("pid")), self.seg_order.get(d["name"], 999)))
        return items

    def _clear_locked(self) -> None:
        if not self._is_tty or self._drawn_lines <= 0:
            return
        k = self._drawn_lines
        sys.stdout.write(f"\x1b[{k}A" + "\r\x1b[2K\n" * k + f"\x1b[{k}A")
        sys.stdout.flush()
        self._drawn_lines = 0

    def _format_lines(self, active: list[dict[str, Any]]) -> list[str]:
        in_flight_frac = sum(min(1.0, float(d.get("done", 0)) / max(1e-6, float(d.get("total", 1)))) for d in active)
        eff_done = min(float(self.total_segs), self.done_segs + in_flight_frac)
        pct = eff_done / self.total_segs
        bar_w = 24
        filled = int(round(pct * bar_w))
        main_bar = "█" * filled + "░" * (bar_w - filled)
        wall = time.monotonic() - self.t_start
        eff_rendered = self.rendered_now + in_flight_frac
        rem_segs = max(0.0, self.total_segs - eff_done)
        eta_str = f"~{_fmt_mmss((wall / eff_rendered) * rem_segs)}" if eff_rendered > 0.05 else "--:--"

        lines = [
            f"  总进度 [{main_bar}] {self.done_segs:2d}/{self.total_segs:<2d} ({pct * 100:5.1f}%) | 已用 {_fmt_mmss(wall)} | 预计剩余 {eta_str}"
        ]
        for d in active:
            done_f = int(d.get("done", 0))
            tot_f = max(1, int(d.get("total", 1)))
            spct = min(1.0, done_f / tot_f)
            sbar_w = 16
            sf = int(round(spct * sbar_w))
            sbar = "█" * sf + "░" * (sbar_w - sf)
            fps = float(d.get("fps", 0.0))
            rem = float(d.get("rem", 0.0))
            rem_s = f"~{_fmt_mmss(rem)}" if fps > 0.01 else "--:--"
            slot = self._slot_for_pid(d.get("pid"))
            core_tag = f"[Core {slot}/{self.num_workers}]" if self.num_workers > 1 else "[Core 1/1]"
            lines.append(
                f"    {core_tag} {d['name']:<12s} [{sbar}] {spct * 100:5.1f}% ({done_f:4d}/{tot_f:<4d} 帧 | {fps:4.1f} fps | 本段剩 {rem_s})"
            )
        return lines

    def _draw_locked(self) -> None:
        active = self._read_active()
        if self._is_tty:
            lines = self._format_lines(active)
            out: list[str] = []
            if self._drawn_lines > 0:
                out.append(f"\x1b[{self._drawn_lines}A")
            for ln in lines:
                out.append(f"\r\x1b[2K{ln}\n")
            extra = self._drawn_lines - len(lines)
            if extra > 0:
                out.append("\r\x1b[2K\n" * extra)
                out.append(f"\x1b[{extra}A")
            sys.stdout.write("".join(out))
            sys.stdout.flush()
            self._drawn_lines = len(lines)
        else:
            if not active:
                return
            now = time.monotonic()
            sig = tuple((d.get("name"), int(d.get("done", 0))) for d in active)
            if sig == self._last_plain_sig and (now - self._last_plain_t) < 6.0:
                return
            self._last_plain_sig = sig
            self._last_plain_t = now
            for ln in self._format_lines(active):
                print(ln, flush=True)

    def _loop(self) -> None:
        interval = 0.5 if self._is_tty else float(os.environ.get("XINGYUN_PROGRESS_INTERVAL", "2.0"))
        while not self._stop_evt.wait(interval):
            with self._lock:
                self._draw_locked()

    def mark_done(self, seg_name: str, seg_elapsed: float) -> None:
        jp = os.path.join(self.prog_dir, f"{seg_name}.json")
        if os.path.exists(jp):
            try:
                os.remove(jp)
            except OSError:
                pass
        with self._lock:
            self.done_segs += 1
            self.rendered_now += 1
            self._clear_locked()
            pct = self.done_segs / self.total_segs
            wall = time.monotonic() - self.t_start
            eta = (wall / self.rendered_now) * (self.total_segs - self.done_segs) if self.rendered_now > 0 else 0.0
            print(
                f"  ✓ {seg_name:<12s} 完成 ({seg_elapsed:5.1f}s) | 总进度 {self.done_segs}/{self.total_segs} ({pct * 100:5.1f}%) | 已用 {_fmt_mmss(wall)} | 预计剩余 ~{_fmt_mmss(eta)}",
                flush=True,
            )
            if self._is_tty and self.done_segs < self.total_segs:
                self._draw_locked()


class IncrementalRenderer:
    """统一的分段增量渲染调度器。"""

    def __init__(
        self,
        out_path: str,
        *,
        cache_dir: str | None = None,
        cache_tag: str | None = None,
        ffmpeg_exe: str | None = None,
    ) -> None:
        self.out_path = os.path.abspath(out_path)
        self.out_dir = os.path.dirname(self.out_path)
        os.makedirs(self.out_dir, exist_ok=True)
        if cache_dir:
            self.cache_dir = os.path.abspath(cache_dir)
        else:
            stem = cache_tag or os.path.splitext(os.path.basename(self.out_path))[0]
            self.cache_dir = os.path.join(self.out_dir, f".cache_{stem}")
        os.makedirs(self.cache_dir, exist_ok=True)
        self.manifest_path = os.path.join(self.cache_dir, "manifest.json")
        self.ffmpeg_exe = ffmpeg_exe or get_ffmpeg()

    def _load_manifest(self) -> dict[str, str]:
        if not os.path.exists(self.manifest_path):
            return {}
        try:
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_manifest(self, manifest: dict[str, str]) -> None:
        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)

    def segment_path(self, name: str) -> str:
        return os.path.join(self.cache_dir, f"{name}.mp4")

    def plan(
        self,
        segments: Sequence[SegmentSpec],
        *,
        only_segments: Sequence[str] | None = None,
        force: bool = False,
    ) -> tuple[list[SegmentSpec], dict[str, str], dict[str, str]]:
        """计算哪些段落需要重渲、哪些可直接命中缓存。"""
        manifest = self._load_manifest()
        hashes = {s.name: compute_segment_hash(s.name, s.fingerprint) for s in segments}
        target_set = set(only_segments) if only_segments else None
        to_render: list[SegmentSpec] = []
        for s in segments:
            sp = self.segment_path(s.name)
            cached_ok = os.path.exists(sp) and os.path.getsize(sp) > 0 and manifest.get(s.name) == hashes[s.name]
            if force or (target_set is not None and s.name in target_set) or not cached_ok:
                to_render.append(s)
        return to_render, hashes, manifest

    def run(
        self,
        segments: Sequence[SegmentSpec],
        *,
        only_segments: Sequence[str] | None = None,
        force: bool = False,
        workers: int = 1,
        before_render: Callable[[list[str]], None] | None = None,
        audio_path: str | None = None,
        audio_start: float = 0.0,
        audio_duration: float | None = None,
        audio_filter: str | None = None,
        audio_bitrate: str = "256k",
        audio_sr: int = 48000,
        copy_audio: bool = False,
    ) -> str:
        """执行增量渲染：仅渲染缺失/变更/指定段落（支持多进程并行）-> 无损拼接 -> 可选混音。"""
        t_all = time.time()
        to_render, hashes, manifest = self.plan(segments, only_segments=only_segments, force=force)
        names = [s.name for s in to_render]
        eff_workers = max(1, min(int(workers or 1), len(to_render))) if to_render else 1
        can_parallel = eff_workers > 1 and all(s.worker_fn is not None for s in to_render)
        print(
            f"[IncrementalRender] cache={self.cache_dir} | workers={eff_workers if can_parallel else 1} | re-render={names or ['none (all cached)']}",
            flush=True,
        )

        if to_render and before_render is not None:
            before_render(names)

        total_segs = len(segments)
        done_segs = total_segs - len(to_render)
        if to_render:
            prog_dir = os.path.join(self.cache_dir, f".progress_{os.getpid()}")
            os.makedirs(prog_dir, exist_ok=True)
            prev_prog_env = os.environ.get("XINGYUN_PROGRESS_DIR")
            os.environ["XINGYUN_PROGRESS_DIR"] = prog_dir
            board = _LiveProgressBoard(
                prog_dir,
                total_segs,
                done_segs,
                [s.name for s in segments],
                num_workers=eff_workers if can_parallel else 1,
            )
            board.start()
            try:
                if can_parallel:
                    with concurrent.futures.ProcessPoolExecutor(max_workers=eff_workers) as pool:
                        fut_map = {
                            pool.submit(_run_worker_entry, spec.worker_fn, self.segment_path(spec.name), spec.worker_args): spec
                            for spec in to_render
                        }
                        for fut in concurrent.futures.as_completed(fut_map):
                            spec = fut_map[fut]
                            elapsed = fut.result()
                            manifest[spec.name] = hashes[spec.name]
                            self._save_manifest(manifest)
                            board.mark_done(spec.name, elapsed)
                else:
                    for spec in to_render:
                        sp = self.segment_path(spec.name)
                        ts = time.time()
                        if spec.render_fn is not None:
                            spec.render_fn(sp)
                        elif spec.worker_fn is not None:
                            spec.worker_fn(sp, *spec.worker_args)
                        else:
                            raise ValueError(f"SegmentSpec '{spec.name}' has neither render_fn nor worker_fn")
                        manifest[spec.name] = hashes[spec.name]
                        self._save_manifest(manifest)
                        board.mark_done(spec.name, time.time() - ts)
            finally:
                board.stop()
                if prev_prog_env is None:
                    os.environ.pop("XINGYUN_PROGRESS_DIR", None)
                else:
                    os.environ["XINGYUN_PROGRESS_DIR"] = prev_prog_env
                shutil.rmtree(prog_dir, ignore_errors=True)

        concat_txt = os.path.join(self.cache_dir, "concat.txt")
        seg_paths = [self.segment_path(s.name) for s in segments]
        concat_and_mux(
            seg_paths,
            self.out_path,
            concat_list_path=concat_txt,
            audio_path=audio_path,
            audio_start=audio_start,
            audio_duration=audio_duration,
            audio_filter=audio_filter,
            audio_bitrate=audio_bitrate,
            audio_sr=audio_sr,
            copy_audio=copy_audio,
            ffmpeg_exe=self.ffmpeg_exe,
        )
        print(f"[IncrementalRender] done -> {self.out_path} ({time.time() - t_all:.1f}s)", flush=True)
        return self.out_path
