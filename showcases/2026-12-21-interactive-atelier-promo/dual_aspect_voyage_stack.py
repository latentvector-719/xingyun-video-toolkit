#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一镜连贯叠牌画廊与横竖同源（16:9 & 9:16）视差运镜模板（通用脱敏版）。

核心技术特征（总长 7.5s，2 段多核增量缓存，零外部素材直接运行）：
  1. 单一连续浮动运镜（cam_z = 1.06 -> 1.00 + 正弦微横移），彻底根除每张海报重置缩放造成的镜头顿挫；
  2. 飞蝶每轻点一次（2.20s / 4.65s）绽放双环金色涟漪，延迟 +0.12s 后下一站海报以 ease_in_out 柔顺叠牌滑入，底层海报自然退后微缩；
  3. GPS 坐标信息卡采用全连续交叉叠化位移（op = p_in * (1 - p_next)），杜绝单帧硬切消失；
  4. 单时间线同时适配 16:9 横版双栏分屏与 9:16 竖版居中安全区布局。

用法：
  .venv/bin/python showcases/2026-12-21-interactive-atelier-promo/dual_aspect_voyage_stack.py --draft --workers 2 -o /tmp/voyage_16x9.mp4
  .venv/bin/python showcases/2026-12-21-interactive-atelier-promo/dual_aspect_voyage_stack.py --aspect 9:16 --draft --workers 2 -o /tmp/voyage_9x16.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(_THIS_DIR)), "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from lib import (  # noqa: E402
    ButterflyWingRig,
    ContinuousSplineTrack,
    FONT_SERIF_LIGHT,
    FONT_SYM,
    FONT_WENKAI,
    HoverOscillation,
    IncrementalRenderer,
    SegmentProgress,
    SegmentSpec,
    SplineKeyframe,
    Sprite,
    add_incremental_args,
    apply_camera_bg,
    blit_sprite,
    build_render_profile,
    cam_blit,
    close_video_writer,
    draw_touch_ripple_roi,
    ease_in_out,
    ease_out,
    glow_sprite,
    make_vignette,
    normalize_peak,
    open_video_writer,
    parse_segments_arg,
    render_text_image,
    seg_progress,
    synth_card_flip_swish,
    synth_celesta_bell,
    to_sprite,
    write_wav_stereo,
)

COL_INK_DARK = (59, 50, 38)
COL_INK_MID = (92, 70, 50)
COL_INK_MUTED = (126, 106, 82)
COL_GOLD_ANTIQUE = (176, 141, 87)
FONT_FALLBACKS = (FONT_WENKAI, FONT_SERIF_LIGHT, FONT_SYM)
TOTAL_DUR = 7.5
CHUNK_BOUNDS = {"seg_a": (0.0, 3.75), "seg_b": (3.75, 7.5)}

DEFAULT_CONFIG: dict[str, Any] = {
    "header_title": "翻开星海《巡航日志》",
    "header_sub": "每一站城市坐标与双向奔赴的记忆",
    "stops": [
        {
            "city": "星海巡礼 · 北境站",
            "date": "02 November 2025",
            "gps": "116.2777° E, 39.9102° N",
            "quote": "这里是启航的新航标，也是星光汇聚的起点",
            "palette": [[22, 36, 78], [74, 132, 210]],
        },
        {
            "city": "星海巡礼 · 南岸站",
            "date": "22 March 2026",
            "gps": "113.4832° E, 23.1771° N",
            "quote": "歌声穿过春夜薄雾，化作破晓前的第一道暖光",
            "palette": [[48, 24, 72], [176, 98, 196]],
        },
        {
            "city": "星海巡礼 · 东海站",
            "date": "18 August 2026",
            "gps": "121.5503° E, 29.8745° N",
            "quote": "潮汐与荧光同频，约好在下一片海岸线重逢",
            "palette": [[18, 52, 64], [82, 186, 178]],
        },
    ],
}


def _sc(v: float, scale: float) -> int:
    return max(1, int(round(v * scale)))


def _layout(aspect: str) -> tuple[int, int, float, float]:
    return (1920, 1080, 960.0, 540.0) if aspect == "16:9" else (1080, 1920, 540.0, 940.0)


def _make_parchment(w: int, h: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / max(1, w - 1) - 0.5) * 2.0
    ny = (yy / max(1, h - 1) - 0.5) * 2.0
    t = (np.clip(np.sqrt(nx * nx * 0.85 + ny * ny * 0.95) / 1.25, 0.0, 1.0) ** 1.35)[..., None]
    bg = np.array([250.0, 245.0, 236.0], np.float32) * (1.0 - t) + np.array([237.0, 224.0, 200.0], np.float32) * t
    return np.clip(bg * make_vignette(w, h, strength=0.07, power=2.0), 0.0, 255.0).astype(np.float32)


def _build_poster_sprite(pw_v: float, ph_v: float, stop: dict[str, Any], idx: int, scale: float) -> Sprite:
    pw, ph = _sc(pw_v, scale), _sc(ph_v, scale)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    nx = (xx / max(1, pw - 1) - 0.5) * 2.0
    ny = (yy / max(1, ph - 1) - 0.42) * 2.0
    orb = np.exp(-(nx * nx + ny * ny) * 1.8)[..., None]
    c0 = np.array(stop["palette"][0], dtype=np.float32)
    c1 = np.array(stop["palette"][1], dtype=np.float32)
    rgb = c0 + (c1 - c0) * orb
    rng = np.random.default_rng(700 + idx)
    for _ in range(36):
        sx, sy = int(rng.integers(8, pw - 8)), int(rng.integers(8, ph - 8))
        rgb[max(0, sy - 1) : sy + 2, max(0, sx - 1) : sx + 2] = 248.0

    base = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    rad = _sc(20, scale)
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=rad, fill=255)
    im = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    im.paste(base, (0, 0), mask)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((1, 1, pw - 2, ph - 2), radius=rad, outline=(*COL_GOLD_ANTIQUE, 210), width=max(1, _sc(2.2, scale)))
    r_ring = int(pw * 0.28)
    d.ellipse((pw // 2 - r_ring, int(ph * 0.46) - r_ring, pw // 2 + r_ring, int(ph * 0.46) + r_ring), outline=(250, 236, 198, 190), width=max(1, _sc(2, scale)))
    t_city = render_text_image([(stop["city"], FONT_SERIF_LIGHT, _sc(pw_v * 0.074, scale), (252, 246, 232, 255))], pad=2, fallbacks=FONT_FALLBACKS)
    t_no = render_text_image([(f"VOYAGE STOP 0{idx + 1}", FONT_SERIF_LIGHT, _sc(pw_v * 0.042, scale), (242, 209, 139, 235))], pad=2, fallbacks=FONT_FALLBACKS)
    im.alpha_composite(t_city, ((pw - t_city.width) // 2, _sc(36, scale)))
    im.alpha_composite(t_no, ((pw - t_no.width) // 2, ph - _sc(56, scale)))
    return glow_sprite(im, (60, 48, 32), max(2.0, 4.0 * scale), 0.0, shadow=True, shadow_radius=max(3.0, 14.0 * scale), shadow_strength=0.36)


def _build_info_card(stop: dict[str, Any], idx: int, aspect: str, scale: float) -> Sprite:
    if aspect == "16:9":
        iw, ih = _sc(710.0, scale), _sc(330.0, scale)
        im = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, iw - 1, ih - 1), radius=_sc(18, scale), fill=(252, 247, 237, 244), outline=(*COL_GOLD_ANTIQUE, 180), width=max(1, _sc(2, scale)))
        s0 = render_text_image([(f"VOYAGE LOG  ·  STOP 0{idx + 1} / 03", FONT_SERIF_LIGHT, _sc(20, scale), (*COL_GOLD_ANTIQUE, 245))], pad=1, fallbacks=FONT_FALLBACKS)
        s1 = render_text_image([(stop["city"], FONT_SERIF_LIGHT, _sc(44, scale), (*COL_INK_DARK, 255))], pad=1, fallbacks=FONT_FALLBACKS)
        s2 = render_text_image([(f"Date · {stop['date']}   |   GPS · {stop['gps']}", FONT_WENKAI, _sc(20, scale), (*COL_INK_MID, 235))], pad=1, fallbacks=FONT_FALLBACKS)
        s3 = render_text_image([(f"“{stop['quote']}”", FONT_WENKAI, _sc(24, scale), (*COL_INK_DARK, 242))], pad=1, fallbacks=FONT_FALLBACKS)
        im.alpha_composite(s0, (_sc(34, scale), _sc(28, scale)))
        im.alpha_composite(s1, (_sc(34, scale), _sc(72, scale)))
        im.alpha_composite(s2, (_sc(34, scale), _sc(152, scale)))
        d.line((_sc(34, scale), _sc(212, scale), iw - _sc(34, scale), _sc(212, scale)), fill=(*COL_GOLD_ANTIQUE, 120), width=1)
        im.alpha_composite(s3, (_sc(34, scale), _sc(240, scale)))
    else:
        iw, ih = _sc(770.0, scale), _sc(190.0, scale)
        im = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle((0, 0, iw - 1, ih - 1), radius=_sc(16, scale), fill=(252, 247, 237, 246), outline=(*COL_GOLD_ANTIQUE, 185), width=max(1, _sc(2, scale)))
        s1 = render_text_image([(f"{stop['city']}  ·  {stop['date']}", FONT_SERIF_LIGHT, _sc(28, scale), (*COL_INK_DARK, 255))], pad=1, fallbacks=FONT_FALLBACKS)
        s2 = render_text_image([(f"GPS · {stop['gps']}", FONT_WENKAI, _sc(19, scale), (*COL_GOLD_ANTIQUE, 245))], pad=1, fallbacks=FONT_FALLBACKS)
        s3 = render_text_image([(f"“{stop['quote']}”", FONT_WENKAI, _sc(22, scale), (*COL_INK_MID, 245))], pad=1, fallbacks=FONT_FALLBACKS)
        im.alpha_composite(s1, ((iw - s1.width) // 2, _sc(22, scale)))
        im.alpha_composite(s2, ((iw - s2.width) // 2, _sc(74, scale)))
        im.alpha_composite(s3, ((iw - s3.width) // 2, _sc(122, scale)))
    return glow_sprite(im, (90, 72, 48), max(1.0, 2.0 * scale), 0.0, shadow=True, shadow_radius=max(2.0, 10.0 * scale), shadow_strength=0.22)


def _build_track(aspect: str) -> ContinuousSplineTrack:
    vw, _vh, scx, _scy = _layout(aspect)
    if aspect == "16:9":
        kfs = [
            SplineKeyframe(0.0, -180.0, 340.0, 134.0, rest_heading=84.0, flap_hz=3.3),
            SplineKeyframe(1.05, 310.0, 285.0, 126.0, rest_heading=74.0, flap_hz=3.1),
            SplineKeyframe(2.20, 855.0, 415.0, 126.0, rest_heading=68.0, flap_hz=3.3),
            SplineKeyframe(3.45, 1240.0, 338.0, 124.0, rest_heading=64.0, flap_hz=3.1),
            SplineKeyframe(4.65, 1545.0, 385.0, 126.0, rest_heading=46.0, flap_hz=3.3),
            SplineKeyframe(6.05, 1595.0, 312.0, 126.0, rest_heading=52.0, flap_hz=2.9, stop=True),
            SplineKeyframe(6.80, 1735.0, 285.0, 129.0, rest_heading=74.0, flap_hz=3.4),
            SplineKeyframe(TOTAL_DUR, vw + 225.0, 195.0, 134.0, rest_heading=78.0, flap_hz=3.9),
        ]
    else:
        kfs = [
            SplineKeyframe(0.0, -180.0, 540.0, 130.0, rest_heading=82.0, flap_hz=3.3),
            SplineKeyframe(1.05, 180.0, 510.0, 124.0, rest_heading=58.0, flap_hz=3.1),
            SplineKeyframe(2.20, scx + 45.0, 442.0, 124.0, rest_heading=86.0, flap_hz=3.3),
            SplineKeyframe(3.45, 855.0, 520.0, 123.0, rest_heading=125.0, flap_hz=3.1),
            SplineKeyframe(4.65, 845.0, 695.0, 125.0, rest_heading=54.0, flap_hz=3.3),
            SplineKeyframe(6.05, 895.0, 625.0, 125.0, rest_heading=56.0, flap_hz=2.9, stop=True),
            SplineKeyframe(6.80, 985.0, 598.0, 128.0, rest_heading=74.0, flap_hz=3.4),
            SplineKeyframe(TOTAL_DUR, vw + 210.0, 505.0, 132.0, rest_heading=76.0, flap_hz=3.9),
        ]
    return ContinuousSplineTrack(kfs, [HoverOscillation(5.0, 6.0, amp_x=11.0, amp_y=9.0)], phase0=1.2)


def _worker_chunk(seg_out: str, seg_name: str, cfg: dict[str, Any]) -> None:
    cv2.setNumThreads(1)
    w, h, fps, scale, aspect = cfg["w"], cfg["h"], cfg["fps"], cfg["scale"], cfg["aspect"]
    _vw, _vh, scx, scy = _layout(aspect)
    t_s, t_e = CHUNK_BOUNDS[seg_name]
    f0, f1 = int(round(t_s * fps)), int(round(t_e * fps))
    c = cfg["text"]

    parch = _make_parchment(w, h)
    t_main = to_sprite(render_text_image([(c["header_title"], FONT_SERIF_LIGHT, _sc(52 if aspect == "16:9" else 46, scale), (*COL_INK_DARK, 255))], pad=4, fallbacks=FONT_FALLBACKS))
    t_sub = to_sprite(render_text_image([(c["header_sub"], FONT_WENKAI, _sc(25 if aspect == "16:9" else 23, scale), (*COL_INK_MUTED, 240))], pad=3, fallbacks=FONT_FALLBACKS))

    pw_v, ph_v = (485.0, 705.0) if aspect == "16:9" else (560.0, 810.0)
    pcx, pcy = (575.0, 588.0) if aspect == "16:9" else (scx, 895.0)
    posters = [_build_poster_sprite(pw_v, ph_v, st, idx, scale) for idx, st in enumerate(c["stops"][:3])]
    infos = [_build_info_card(st, idx, aspect, scale) for idx, st in enumerate(c["stops"][:3])]

    bf = ButterflyWingRig(tex_size=max(110, _sc(200, scale)))
    trk = _build_track(aspect)
    taps = (0.0, 2.20, 4.65)

    proc = open_video_writer(seg_out, w, h, fps, crf=20 if cfg["draft"] else 16, preset="veryfast" if cfg["draft"] else "fast", gop=fps, encoder=cfg["encoder"])
    prog = SegmentProgress(seg_name, f1 - f0)
    try:
        for i in range(f1 - f0):
            t = (f0 + i) / fps
            u_cam = ease_in_out(seg_progress(t, 0.0, TOTAL_DUR))
            cz = 1.06 - 0.06 * u_cam
            cdx = math.sin(u_cam * math.pi) * (12.0 if aspect == "16:9" else 7.0)

            frame = apply_camera_bg(parch, cz, cdx, 0.0, scale)
            p_hdr = ease_out(seg_progress(t, 0.0, 0.45))
            blit_sprite(frame, t_main, scx, 104.0 if aspect == "16:9" else 282.0, opacity=p_hdr, scale=scale)
            blit_sprite(frame, t_sub, scx, 160.0 if aspect == "16:9" else 344.0, opacity=p_hdr * 0.92, scale=scale)

            starts = [0.0, taps[1] + 0.12, taps[2] + 0.12]
            durs = [0.58, 0.84, 0.84]
            curves = [ease_in_out(seg_progress(t, starts[k], starts[k] + durs[k])) for k in range(3)]

            for idx in range(3):
                pe = curves[idx]
                if pe <= 0.002:
                    continue
                d_stack = sum(curves[j] for j in range(idx + 1, 3))
                sc_k = max(0.87, 1.0 - 0.062 * d_stack)
                xo = (1.0 - pe) * (70.0 if (idx > 0 and aspect == "16:9") else 0.0) - d_stack * (14.0 if aspect == "16:9" else 0.0)
                yo = (1.0 - pe) * (185.0 if aspect == "16:9" else 205.0) - d_stack * 24.0
                op_k = min(1.0, pe * 1.25) * max(0.50, 1.0 - 0.23 * d_stack)
                cam_blit(frame, posters[idx], pcx + xo, pcy + yo, cz, cdx, 0.0, scx, scy, opacity=op_k, scale=scale, extra_scale=sc_k)

            for idx in range(3):
                p_in = curves[idx]
                p_out = curves[idx + 1] if idx < 2 else 0.0
                op_i = p_in * (1.0 - p_out)
                if op_i <= 0.005:
                    continue
                dy_i = (1.0 - p_in) * 26.0 - p_out * 22.0
                ix, iy = (1245.0, 588.0 + dy_i) if aspect == "16:9" else (scx, 1445.0 + dy_i)
                cam_blit(frame, infos[idx], ix, iy, cz, cdx, 0.0, scx, scy, opacity=op_i, scale=scale, depth=0.62)

            for tap_t in (taps[1], taps[2]):
                if tap_t <= t <= tap_t + 0.58:
                    bx, by, _ = trk.pos_at(tap_t)
                    draw_touch_ripple_roi(frame, bx, by, seg_progress(t, tap_t, tap_t + 0.58), scale, max_r_v=145.0)
            bf.draw_track(frame, trk, t, scale, t_min=0.0)
            proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
            prog.update(i + 1)
    finally:
        close_video_writer(proc)


def _synth_audio(wav_path: str, sr: int = 48000) -> str:
    n = int(round(TOTAL_DUR * sr))
    t = np.arange(n, dtype=np.float32) / float(sr)
    pad = (0.10 * np.sin(2.0 * np.pi * 293.66 * t) + 0.08 * np.sin(2.0 * np.pi * 440.0 * t + 0.6)) * (np.sin(np.pi * np.clip(t / TOTAL_DUR, 0.0, 1.0)) ** 0.3)
    out = np.stack([pad, pad], axis=1).astype(np.float32)
    for sec, f in ((2.20, 987.77), (4.65, 1174.66)):
        c1 = synth_celesta_bell(sr, freq=f, gain=0.22)
        c2 = synth_card_flip_swish(sr, gain=0.18)
        i0 = int(round(sec * sr))
        out[i0 : min(n, i0 + len(c1))] += c1[: max(0, min(n, i0 + len(c1)) - i0)]
        j0 = int(round((sec + 0.12) * sr))
        out[j0 : min(n, j0 + len(c2))] += c2[: max(0, min(n, j0 + len(c2)) - j0)]
    write_wav_stereo(wav_path, normalize_peak(out, 0.90), sr=sr)
    return wav_path


def main() -> None:
    ap = argparse.ArgumentParser(description="一镜连贯叠牌画廊与横竖同源视差运镜模板")
    ap.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9")
    ap.add_argument("--res", choices=["1080p", "4k"], default="1080p")
    ap.add_argument("--config", default="")
    ap.add_argument("--init-config", default="")
    ap.add_argument("-o", "--output", default="/tmp/dual_aspect_voyage_demo.mp4")
    add_incremental_args(ap)
    args = ap.parse_args()

    if args.init_config:
        with open(args.init_config, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
        print(f"Wrote default config -> {args.init_config}")
        return

    text_cfg = dict(DEFAULT_CONFIG)
    if args.config:
        with open(args.config, "r", encoding="utf-8") as f:
            text_cfg.update(json.load(f))

    base_w, base_h = (1920, 1080) if args.aspect == "16:9" else (1080, 1920)
    mult = 2 if (args.res == "4k" and not args.draft) else 1
    prof = build_render_profile(args, width=base_w * mult, height=base_h * mult, fps=60, draft_scale=0.5, draft_fps=30)
    prof.scale = prof.width / float(base_w)

    renderer = IncrementalRenderer(args.output, cache_dir=args.cache_dir or None)
    os.makedirs(renderer.cache_dir, exist_ok=True)
    wav_path = _synth_audio(os.path.join(renderer.cache_dir, "voyage_audio.wav"))

    w_cfg = {"w": prof.width, "h": prof.height, "fps": prof.fps, "scale": prof.scale, "aspect": args.aspect, "encoder": prof.encoder, "draft": prof.draft, "text": text_cfg}
    specs = [
        SegmentSpec("seg_a", fingerprint={"v": 1, "c": w_cfg}, worker_fn=_worker_chunk, worker_args=("seg_a", w_cfg)),
        SegmentSpec("seg_b", fingerprint={"v": 1, "c": w_cfg}, worker_fn=_worker_chunk, worker_args=("seg_b", w_cfg)),
    ]
    renderer.run(specs, only_segments=parse_segments_arg(args.segments), force=args.force, workers=prof.workers, audio_path=wav_path, audio_duration=TOTAL_DUR)


if __name__ == "__main__":
    main()
