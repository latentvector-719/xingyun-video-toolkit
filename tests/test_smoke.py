#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""星雲小工坊工具库轻量冒烟测试（零外部测试框架依赖，~3 秒跑完）。

运行：
  .venv/bin/python tests/test_smoke.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TOOLS = os.path.join(_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

from lib import (
    ButterflyWingRig,
    ContinuousSplineTrack,
    FONT_BOLD,
    FONT_FLOW,
    FONT_REG,
    HoverOscillation,
    IncrementalRenderer,
    SegmentProgress,
    SegmentSpec,
    SplineKeyframe,
    apply_camera_bg,
    apply_diagonal_sheen_roi,
    blit_sprite_uint8,
    blur_sprite,
    cam_blit,
    cam_focus,
    camera_shake,
    chromatic_aberration,
    close_video_writer,
    convolve_hall_reverb,
    draw_four_point_star,
    draw_touch_ripple_roi,
    get_ffmpeg,
    inpaint_bright_strokes,
    laplacian_pyramid_blend,
    make_vignette,
    normalize_peak,
    open_video_writer,
    probe_video,
    render_gradient_text,
    rotate_sprite_rgba,
    synth_card_flip_swish,
    synth_celesta_bell,
    synth_corridor_flythrough,
    synth_riser,
    synth_sub_pulse,
    time_varying_lowpass,
    to_sprite,
    warp_sprite_3d_y,
)


def _worker_solid(out_path: str, w: int, h: int, fps: int, n_frames: int, color: tuple[int, int, int]) -> None:
    proc = open_video_writer(out_path, w, h, fps, encoder="libx264")
    prog = SegmentProgress(out_path, n_frames, interval_sec=0.1)
    fr = np.full((h, w, 3), color, dtype=np.uint8).tobytes()
    try:
        for i in range(n_frames):
            proc.stdin.write(fr)
            prog.update(i + 1)
    finally:
        close_video_writer(proc)


def run_smoke_tests() -> None:
    # 1. FFmpeg & cross-platform fonts
    ff = get_ffmpeg()
    assert os.path.isfile(ff), f"FFmpeg missing: {ff}"
    for fp in (FONT_REG, FONT_BOLD, FONT_FLOW):
        assert os.path.isfile(fp), f"Font missing: {fp}"
    img = render_gradient_text("测试星海", FONT_FLOW, 48, (255, 255, 255), (255, 200, 120))
    assert img.width > 50 and img.height > 20, "Gradient text render failed"

    # 2. Vignette, optical compositing, inpaint & audio DSP helpers
    vig = make_vignette(128, 72)
    assert vig.shape == (72, 128, 1) and float(vig.max()) <= 1.001
    star = draw_four_point_star(32, (255, 240, 220, 255))
    spr = blur_sprite(to_sprite(star), 1.5)
    canvas_u8 = np.full((72, 128, 3), 24, dtype=np.uint8)
    blit_sprite_uint8(canvas_u8, spr, 64, 36, opacity=0.9)
    ca = chromatic_aberration(canvas_u8, 2)
    sh = camera_shake(ca, 1.5, -1.0)
    cleaned = inpaint_bright_strokes(sh, (0, 36, 64, 128), diff_thresh=4.0)
    assert cleaned.shape == canvas_u8.shape
    pyr_mask = np.linspace(0.0, 1.0, 128, dtype=np.float32)[None, :].repeat(72, axis=0)
    pyr_out = laplacian_pyramid_blend(canvas_u8, np.full_like(canvas_u8, 180), pyr_mask, levels=4)
    assert pyr_out.shape == canvas_u8.shape and 80.0 < float(pyr_out.mean()) < 130.0
    pulse = synth_sub_pulse(sr=8000, duration=0.25)
    riser = synth_riser(sr=8000, duration=0.25)
    filtered = time_varying_lowpass(pulse + riser, np.linspace(300.0, 3200.0, len(pulse)), sr=8000)
    reverb = convolve_hall_reverb(filtered[:400], sr=8000, ir_duration=0.3)
    normed = normalize_peak(reverb * 5.0, target_peak=0.95)
    assert filtered.shape == pulse.shape and float(np.abs(normed).max()) <= 0.951

    # 2b. 3D spline rig, S¹ geodesic heading smoothness, 2.5D camera & UI foley DSP
    bell = synth_celesta_bell(sr=8000, duration=0.2)
    swish = synth_card_flip_swish(sr=8000, duration=0.2)
    corridor_sfx = synth_corridor_flythrough(sr=8000, duration=0.5)
    assert bell.shape == (1600, 2) and swish.shape == (1600, 2) and corridor_sfx.shape == (4000, 2)

    trk = ContinuousSplineTrack(
        [
            SplineKeyframe(0.0, 20.0, 50.0, 64.0, rest_heading=45.0, stop=True),
            SplineKeyframe(0.5, 64.0, 36.0, 68.0, rest_heading=90.0),
            SplineKeyframe(1.0, 110.0, 24.0, 60.0, rest_heading=75.0),
        ],
        [HoverOscillation(0.1, 0.4, amp_x=6.0, amp_y=4.0)],
    )
    heads = [trk.sample(k / 60.0).heading_deg for k in range(61)]
    assert max(abs(heads[i + 1] - heads[i]) for i in range(60)) < 4.5, "Spline heading rate limit violated"

    frame_f = apply_camera_bg(np.full((72, 128, 3), 240.0, dtype=np.float32), *cam_focus(1.12, 48.0, 30.0, 64.0, 36.0), scale=1.0)
    w_spr = rotate_sprite_rgba(warp_sprite_3d_y(spr, 0.45), 15.0)
    cam_blit(frame_f, w_spr, 64.0, 36.0, 1.05, 0.0, 0.0, 64.0, 36.0, scale=1.0)
    apply_diagonal_sheen_roi(frame_f, 64.0, 36.0, 40.0, 40.0, 0.5, scale=1.0)
    draw_touch_ripple_roi(frame_f, 64.0, 36.0, 0.4, scale=1.0, max_r_v=28.0)
    rig = ButterflyWingRig(tex_size=84)
    rig.draw_track(frame_f, trk, 0.5, scale=1.0)
    assert frame_f.shape == (72, 128, 3)

    # 3. 2-core IncrementalRenderer + probe_video + inspect_video contact sheet
    with tempfile.TemporaryDirectory(prefix="xingyun_smoke_") as d:
        out_mp4 = os.path.join(d, "smoke.mp4")
        specs = [
            SegmentSpec("seg1", {"c": 1}, worker_fn=_worker_solid, worker_args=(128, 72, 15, 15, (30, 50, 90))),
            SegmentSpec("seg2", {"c": 2}, worker_fn=_worker_solid, worker_args=(128, 72, 15, 15, (90, 40, 60))),
        ]
        IncrementalRenderer(out_mp4).run(specs, workers=2, force=True)
        info = probe_video(out_mp4)
        assert info.width == 128 and info.height == 72 and info.duration >= 1.8, f"Unexpected info: {info}"

        sheet = os.path.join(d, "sheet.jpg")
        subprocess.run(
            [sys.executable, os.path.join(_TOOLS, "inspect_video.py"), out_mp4, "--grid", sheet, "--cols", "2", "--rows", "1"],
            check=True,
            capture_output=True,
        )
        assert os.path.isfile(sheet) and os.path.getsize(sheet) > 1000, "Contact sheet generation failed"

    print("[SMOKE TEST PASSED] All core toolkit modules verified.")


if __name__ == "__main__":
    run_smoke_tests()
