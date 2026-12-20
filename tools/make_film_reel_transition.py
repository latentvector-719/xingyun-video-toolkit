"""Render a preview clip with a 6-second vintage film-projector reel flashback (using selected highlight frames) bridging two videos."""

import argparse
import math
import os
import sys
import subprocess
import tempfile
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def generate_reel_sfx(
    wav_path: str,
    total_dur: float,
    reel_start: float,
    reel_dur: float,
    cut_times: list[float],
    sr: int = 44100,
) -> None:
    """Synthesize continuous vintage 35mm projector motor/sprocket sound + crisp slide/frame-change clicks at each cut_time."""
    rng = np.random.default_rng(6006)
    n_samples = int(total_dur * sr)
    sfx = np.zeros(n_samples, dtype=np.float64)

    t_start = max(0.0, reel_start - 0.55)
    t_end = min(total_dur, reel_start + reel_dur + 0.65)
    s0 = int(t_start * sr)
    s1 = int(t_end * sr)
    n_tr = s1 - s0
    t = np.linspace(0.0, n_tr / sr, n_tr, endpoint=False)

    # Smooth overall envelope
    env = np.ones(n_tr, dtype=np.float64)
    fi = int(0.45 * sr)
    fo = int(0.60 * sr)
    env[:fi] = np.linspace(0.0, 1.0, fi)
    env[-fo:] = np.linspace(1.0, 0.0, fo) ** 1.6

    # 1. Projector motor hum & gentle optical hiss
    hum = (
        0.038 * np.sin(2 * np.pi * 58.0 * t)
        + 0.022 * np.sin(2 * np.pi * 116.0 * t)
        + 0.012 * np.sin(2 * np.pi * 174.0 * t)
    )
    hiss = rng.normal(0.0, 0.014, n_tr)
    crackle = np.zeros(n_tr, dtype=np.float64)
    for pos in rng.integers(0, max(1, n_tr - 25), size=int((t_end - t_start) * 35)):
        plen = int(rng.integers(4, 20))
        crackle[pos : pos + plen] += rng.normal(0.0, rng.uniform(0.05, 0.14), plen) * np.exp(-np.linspace(0, 4, plen))

    # 2. Continuous mechanical sprocket chatter (~14 -> 34 Hz accelerating strongly through the reel)
    chatter = np.zeros(n_tr, dtype=np.float64)
    cur_t = 0.0
    total_tr = t_end - t_start
    while cur_t < total_tr:
        prog = cur_t / max(total_tr, 1e-6)
        rate = 14.0 + 22.0 * (prog ** 1.7)
        idx = int(cur_t * sr)
        clen = min(int(0.011 * sr), n_tr - idx)
        if clen > 0:
            ct = np.linspace(0.0, clen / sr, clen, endpoint=False)
            cenv = np.exp(-ct * 380.0)
            burst = (
                0.55 * np.sin(2 * np.pi * (460.0 + rng.uniform(-45, 45)) * ct)
                + 0.45 * rng.normal(0.0, 0.45, clen)
            ) * cenv
            chatter[idx : idx + clen] += burst * rng.uniform(0.11, 0.17)
        cur_t += 1.0 / rate

    # 3. Distinct mechanical film-advance / slide-change clack & subtle whoosh at each photo transition
    advances = np.zeros(n_tr, dtype=np.float64)
    for idx_c, abs_ct in enumerate(cut_times):
        rel = abs_ct - t_start
        if 0.0 <= rel < total_tr:
            pos = int(rel * sr)
            # Mechanical double-click (shutter close + advance)
            clen = min(int(0.045 * sr), n_tr - pos)
            if clen > 0:
                ct = np.linspace(0.0, clen / sr, clen, endpoint=False)
                click1 = np.exp(-ct * 260.0) * (0.6 * np.sin(2 * np.pi * 680.0 * ct) + 0.4 * rng.normal(0, 0.6, clen))
                click2 = np.exp(-np.maximum(0.0, ct - 0.015) * 300.0) * (ct >= 0.015) * (
                    0.5 * np.sin(2 * np.pi * 920.0 * ct) + 0.5 * rng.normal(0, 0.5, clen)
                )
                amp = 0.28 if idx_c < len(cut_times) - 1 else 0.42
                advances[pos : pos + clen] += (click1 + click2) * amp

            # Soft light-burn whoosh on entry and final exit cut
            if idx_c in (0, len(cut_times) - 1):
                sigma = 0.16 if idx_c == 0 else 0.22
                wenv = np.exp(-0.5 * ((t - rel) / sigma) ** 2)
                wn = np.convolve(rng.normal(0.0, 0.20, n_tr), np.ones(13) / 13.0, mode="same")
                advances += wenv * wn

    mix = (hum + hiss + crackle + chatter + advances) * env
    peak = np.max(np.abs(mix)) + 1e-9
    mix = mix / peak * 0.74
    sfx[s0:s1] = mix

    pcm = (np.stack([np.clip(sfx, -1.0, 1.0), np.clip(sfx, -1.0, 1.0)], axis=1) * 32767).astype(np.int16)
    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def extract_frames(ffmpeg_exe: str, video_path: str, start_sec: float, duration_sec: float, w: int, h: int, fps: int) -> list[np.ndarray]:
    cmd = [
        ffmpeg_exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start_sec:.3f}",
        "-i",
        video_path,
        "-t",
        f"{duration_sec:.3f}",
        "-vf",
        f"scale={w}:{h}:flags=lanczos,fps={fps}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    assert proc.stdout is not None
    frame_bytes = w * h * 3
    frames: list[np.ndarray] = []
    while True:
        buf = proc.stdout.read(frame_bytes)
        if len(buf) < frame_bytes:
            break
        frames.append(np.frombuffer(buf, dtype=np.uint8).reshape((h, w, 3)).copy())
    proc.wait()
    return frames


def make_vignette(w: int, h: int) -> np.ndarray:
    y, x = np.ogrid[:h, :w]
    nx = (x - w / 2.0) / (w * 0.50)
    ny = (y - h / 2.0) / (h * 0.52)
    vig = np.clip(1.0 - 0.56 * (nx * nx + ny * ny), 0.16, 1.0).astype(np.float32)
    return vig[:, :, None]


def make_leak_masks(w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    y, x = np.mgrid[:h, :w].astype(np.float32)
    nx, ny = x / w, y / h
    m1 = np.exp(-(((nx - 0.14) / 0.32) ** 2 + ((ny - 0.44) / 0.55) ** 2))[:, :, None]
    m2 = np.exp(-(((nx - 0.86) / 0.34) ** 2 + ((ny - 0.56) / 0.52) ** 2))[:, :, None]
    return m1, m2


def prep_photo_frame(img_bgr: np.ndarray, w: int, h: int, progress: float, zoom_dir: float) -> np.ndarray:
    """Apply subtle Ken Burns zoom & slight crop so still frame fills film gate dynamically."""
    scale = 1.08 + 0.05 * (progress if zoom_dir > 0 else (1.0 - progress))
    nw, nh = int(round(w * scale)), int(round(h * scale))
    resized = cv2.resize(img_bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    x0 = (nw - w) // 2
    y0 = (nh - h) // 2
    return resized[y0 : y0 + h, x0 : x0 + w]


def apply_vintage_projector(
    frame_u8: np.ndarray,
    intensity: float,
    flash: float,
    scroll_y: float,
    rng: np.random.Generator,
    vignette: np.ndarray,
    leak1: np.ndarray,
    leak2: np.ndarray,
    scratches: list[dict],
    frame_idx: int,
    extra_jitter: float = 0.0,
) -> np.ndarray:
    """Overlay authentic vintage 35mm projector grain, warm grading, gate weave, scratches, sprockets, and light leaks."""
    h, w, _ = frame_u8.shape
    img = frame_u8.astype(np.float32)

    # 1. Mechanical gate weave jitter
    j_scale = intensity * (1.0 + extra_jitter * 2.2)
    jx = rng.uniform(-7.0, 7.0) * j_scale
    jy = rng.uniform(-10.0, 10.0) * j_scale
    if abs(jx) > 0.3 or abs(jy) > 0.3:
        M = np.float32([[1, 0, jx], [0, 1, jy]])
        img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE)

    # 2. Subtle chromatic shift on high jitter/cut moments
    if extra_jitter > 0.25:
        shift = max(1, int(round(5.0 * extra_jitter)))
        img[:, :, 2] = np.roll(img[:, :, 2], shift, axis=1)
        img[:, :, 0] = np.roll(img[:, :, 0], -shift, axis=1)

    # 3. Warm Kodak/vintage film color grading (keeps original colors recognizable while giving warm nostalgic patina)
    gray = (0.114 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.299 * img[:, :, 2])[:, :, None]
    warm = np.concatenate(
        [
            img[:, :, 0:1] * 0.80 + gray * 0.08,
            img[:, :, 1:2] * 0.94 + gray * 0.05,
            np.clip(img[:, :, 2:3] * 1.08 + gray * 0.08 + 8.0, 0, 255),
        ],
        axis=2,
    )
    # Slight lifted blacks (faded film look)
    warm = warm * 0.92 + 12.0
    grade_mix = 0.72 * intensity
    img = img * (1.0 - grade_mix) + warm * grade_mix

    # 4. Projector bulb flicker
    flicker = 1.0 + intensity * (0.13 * math.sin(frame_idx * 1.35) + rng.uniform(-0.12, 0.10))
    img *= max(0.35, flicker)

    # 5. Vignette
    img = img * (1.0 - 0.72 * intensity + 0.72 * intensity * vignette)

    # 6. Film grain
    gh, gw = h // 3, w // 3
    small_g = rng.normal(0.0, 18.0 * intensity, (gh, gw)).astype(np.float32)
    grain = cv2.resize(small_g, (w, h), interpolation=cv2.INTER_LINEAR)
    img += grain[:, :, None]

    # 7. Persistent drifting vertical scratches + random dust
    for s in scratches:
        s["x"] += s["vx"] + rng.uniform(-0.6, 0.6)
        if s["x"] < 140 or s["x"] > w - 140:
            s["x"] = rng.uniform(150, w - 150)
        if rng.random() < 0.70 * intensity:
            sx = int(s["x"])
            delta = (70.0 if s["bright"] else -50.0) * s["alpha"] * intensity
            img[:, sx : sx + s["w"], :] += delta

    for _ in range(int(4 + 12 * intensity)):
        dx = int(rng.integers(120, w - 120))
        dy = int(rng.integers(20, h - 20))
        r = int(rng.choice([1, 1, 2]))
        c = 225.0 if rng.random() < 0.45 else 15.0
        cv2.circle(img, (dx, dy), r, (c, c, c), -1)

    # 8. Warm amber-orange light leak & flash burn
    if intensity > 0.15 or flash > 0.03:
        w1 = 0.5 + 0.5 * math.sin(frame_idx * 0.11)
        leak_field = leak1 * (0.35 + 0.75 * w1) + leak2 * (1.10 - 0.75 * w1)
        amber = np.array([28.0, 120.0, 255.0], dtype=np.float32)
        img += leak_field * amber * (0.28 * intensity + 0.85 * flash)

    if flash > 0.02:
        warm_white = np.array([215.0, 236.0, 255.0], dtype=np.float32)
        img += warm_white * (flash * 0.85)

    out = np.clip(img, 0, 255).astype(np.uint8)

    # 9. 35mm dark film borders + moving sprocket holes
    if intensity > 0.10:
        strip_w = int(98 * min(1.0, intensity * 1.3))
        if strip_w > 12:
            b_alpha = min(0.92, intensity * 1.15)
            out[:, :strip_w] = (out[:, :strip_w] * (1.0 - b_alpha)).astype(np.uint8)
            out[:, w - strip_w :] = (out[:, w - strip_w :] * (1.0 - b_alpha)).astype(np.uint8)
            # Soft inner film gate rounded edge shadow
            out[:, strip_w : strip_w + 4] = (out[:, strip_w : strip_w + 4] * 0.35).astype(np.uint8)
            out[:, w - strip_w - 4 : w - strip_w] = (out[:, w - strip_w - 4 : w - strip_w] * 0.35).astype(np.uint8)

            pitch = 132
            hole_w = max(14, int(strip_w * 0.46))
            hole_h = 34
            offset = int(scroll_y) % pitch
            hv = int(232 * b_alpha)
            for y0 in range(-pitch + offset, h + pitch, pitch):
                y1 = y0 + hole_h
                if y1 < 0 or y0 >= h:
                    continue
                for xc in (strip_w // 2, w - strip_w // 2):
                    cv2.rectangle(out, (xc - hole_w // 2, y0), (xc + hole_w // 2, y1), (hv, hv, hv), -1)

    return out


def vertical_film_advance(prev_img: np.ndarray, next_img: np.ndarray, p: float) -> np.ndarray:
    """Simulate a physical 35mm film strip advancing upward between two frames with a black frame-divider bar."""
    h, w, _ = prev_img.shape
    bar_h = 36
    # Ease-in-out curve for crisp mechanical advance
    e = p * p * (3.0 - 2.0 * p)
    shift = int(round(e * (h + bar_h)))

    out = np.zeros((h, w, 3), dtype=np.uint8)
    # Previous frame sliding up
    prev_end = h - shift
    if prev_end > 0:
        out[:prev_end] = prev_img[shift:]
    # Next frame sliding in from bottom below the black divider bar
    next_start = h + bar_h - shift
    if next_start < h:
        dst_y0 = max(0, next_start)
        src_y0 = max(0, -next_start)
        copy_h = h - dst_y0
        out[dst_y0 : dst_y0 + copy_h] = next_img[src_y0 : src_y0 + copy_h]
    return out


def render_text_layer(
    text: str,
    font_path: str,
    font_size: int,
    w: int,
    h: int,
    y_center: int,
    letter_spacing: int = 8,
) -> tuple[np.ndarray, np.ndarray]:
    """Pre-render an RGBA calligraphic text layer with soft dark shadow & warm vintage glow, returning (bgr_float, alpha_float)."""
    font = ImageFont.truetype(font_path, font_size)
    # Measure total width with custom letter spacing
    char_widths = [font.getbbox(ch)[2] - font.getbbox(ch)[0] for ch in text]
    total_w = sum(char_widths) + letter_spacing * max(0, len(text) - 1)
    start_x = (w - total_w) // 2

    # Draw crisp white text mask
    mask_img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask_img)
    cx = start_x
    for ch, cw in zip(text, char_widths):
        bbox = font.getbbox(ch)
        ch_h = bbox[3] - bbox[1]
        cy = y_center - ch_h // 2 - bbox[1]
        draw.text((cx - bbox[0], cy), ch, font=font, fill=255)
        cx += cw + letter_spacing

    # Create soft dark drop shadow & warm white glow layers
    shadow = mask_img.filter(ImageFilter.GaussianBlur(radius=14))
    glow = mask_img.filter(ImageFilter.GaussianBlur(radius=7))

    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # Subtle dark backdrop shadow for readability over bright highlights
    shadow_rgba = Image.new("RGBA", (w, h), (12, 8, 6, 0))
    shadow_alpha = shadow.point(lambda p: int(min(255, p * 0.85)))
    shadow_rgba.putalpha(shadow_alpha)
    canvas = Image.alpha_composite(canvas, shadow_rgba)

    # Warm starlight glow
    glow_rgba = Image.new("RGBA", (w, h), (255, 240, 215, 0))
    glow_alpha = glow.point(lambda p: int(min(255, p * 0.55)))
    glow_rgba.putalpha(glow_alpha)
    canvas = Image.alpha_composite(canvas, glow_rgba)

    # Main crisp warm-white ink
    ink_rgba = Image.new("RGBA", (w, h), (255, 250, 242, 0))
    ink_rgba.putalpha(mask_img)
    canvas = Image.alpha_composite(canvas, ink_rgba)

    arr = np.array(canvas, dtype=np.float32)
    bgr = arr[:, :, [2, 1, 0]]
    alpha = arr[:, :, 3:4] / 255.0
    return bgr, alpha


def build_reel_preview(
    v1_path: str,
    v2_path: str,
    photo_paths: list[str],
    out_path: str,
    v1_start: float = 267.8,
    v1_dur: float = 3.6,
    v2_start: float = 0.0,
    v2_dur: float = 6.2,
    reel_dur: float = 5.0,
    outro_dur: float = 3.8,
    font_path: str | None = None,
    text_line1: str = "",
    text_line2: str = "",
    outro_line1: str = "",
    outro_line2: str = "",
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
) -> None:
    _script_dir = os.path.dirname(os.path.abspath(__file__))
    if _script_dir not in sys.path:
        sys.path.insert(0, _script_dir)
    from lib import SegmentProgress, get_ffmpeg

    ffmpeg_exe = get_ffmpeg()

    print("Decoding clip 1 tail & clip 2 head...")
    f1 = extract_frames(ffmpeg_exe, v1_path, v1_start, v1_dur, width, height, fps)
    f2 = extract_frames(ffmpeg_exe, v2_path, v2_start, v2_dur, width, height, fps)

    photos = []
    for p in photo_paths:
        im = cv2.imread(p)
        if im is None:
            raise FileNotFoundError(p)
        photos.append(im)

    # Distribute reel_dur across photos with clear exponential acceleration (~0.90s -> ~0.08s)
    n_p = len(photos)
    decay = 0.855
    weights = [decay ** i for i in range(n_p)]
    w_sum = sum(weights)
    photo_frames_counts = [max(5, int(round(reel_dur * fps * (wt / w_sum)))) for wt in weights]
    reel_frames = sum(photo_frames_counts)
    reel_dur_actual = reel_frames / fps

    n1, n2 = len(f1), len(f2)
    pre_fade_f = int(0.60 * fps)   # Projector effect fades in over last 0.6s of clip 1
    post_fade_f = int(0.65 * fps)  # Smooth dissolve into clip 2
    has_outro = bool(font_path and (outro_line1 or outro_line2) and outro_dur > 0)
    outro_frames = int(round(outro_dur * fps)) if has_outro else 0

    total_frames = n1 + reel_frames + outro_frames + n2
    total_dur = total_frames / fps

    # Compute exact cut timestamps for audio clacks
    cut_times = [n1 / fps]
    acc = n1
    for cnt in photo_frames_counts:
        acc += cnt
        cut_times.append(acc / fps)

    print(
        f"Clip1: {n1/fps:.2f}s | Film Reel: {reel_dur_actual:.2f}s ({n_p} photos) | "
        f"Outro Card: {outro_frames/fps:.2f}s | Clip2: {n2/fps:.2f}s | Total: {total_dur:.2f}s"
    )

    vignette = make_vignette(width, height)
    leak1, leak2 = make_leak_masks(width, height)
    rng = np.random.default_rng(6006)
    scratches = [
        {"x": rng.uniform(160, width - 160), "vx": rng.uniform(-1.0, 1.0), "alpha": rng.uniform(0.25, 0.55), "w": int(rng.choice([1, 1, 2])), "bright": rng.random() < 0.65}
        for _ in range(7)
    ]

    # Pre-render optional calligraphic text overlay layers
    t1_layer = None
    t2_layer = None
    if font_path and text_line1:
        y1 = height // 2 - 58 if text_line2 else height // 2
        t1_layer = render_text_layer(text_line1, font_path, 78, width, height, y1, letter_spacing=10)
    if font_path and text_line2:
        t2_layer = render_text_layer(text_line2, font_path, 78, width, height, height // 2 + 58, letter_spacing=10)

    o1_layer = None
    o2_layer = None
    if has_outro:
        assert font_path is not None
        if outro_line1:
            oy1 = height // 2 - 50 if outro_line2 else height // 2
            o1_layer = render_text_layer(outro_line1, font_path, 62, width, height, oy1, letter_spacing=8)
        if outro_line2:
            o2_layer = render_text_layer(outro_line2, font_path, 62, width, height, height // 2 + 50, letter_spacing=8)

    # Pre-generate subtle drifting starfield coordinates for the outro card (matching Part 2's deep-blue cosmic tone)
    star_rng = np.random.default_rng(202411)
    n_stars = 140
    stars_x = star_rng.uniform(0, width, n_stars)
    stars_y = star_rng.uniform(0, height, n_stars)
    stars_r = star_rng.choice([1, 1, 1, 2, 2], size=n_stars)
    stars_b = star_rng.uniform(110, 235, n_stars)
    stars_vy = star_rng.uniform(-0.35, -0.08, n_stars)
    stars_phase = star_rng.uniform(0, 2 * math.pi, n_stars)

    # Soft central radial scrim mask to keep text readable over bright highlights
    yy, xx = np.ogrid[:height, :width]
    scrim_mask = np.exp(-(((xx - width / 2.0) / (width * 0.36)) ** 2 + ((yy - height / 2.0) / (height * 0.22)) ** 2)).astype(np.float32)[:, :, None]
    # Deep cosmic blue gradient base for outro card
    ny_grid = (yy / height).astype(np.float32)
    nx_grid = ((xx - width / 2.0) / (width * 0.65)).astype(np.float32)
    cosmic_glow = np.exp(-(nx_grid * nx_grid + ((ny_grid - 0.5) * 1.4) ** 2)).astype(np.float32)
    outro_bg_base = np.zeros((height, width, 3), dtype=np.float32)
    outro_bg_base[:, :, 0] = 24.0 + 34.0 * cosmic_glow   # B (deep starry blue)
    outro_bg_base[:, :, 1] = 12.0 + 18.0 * cosmic_glow   # G
    outro_bg_base[:, :, 2] = 8.0 + 10.0 * cosmic_glow    # R

    with tempfile.TemporaryDirectory() as tmpdir:
        sfx_wav = os.path.join(tmpdir, "reel_sfx.wav")
        generate_reel_sfx(sfx_wav, total_dur, n1 / fps, reel_dur_actual, cut_times)

        # Mix audio:
        # Clip1 audio fades out into the start of the reel;
        # Clip2 audio starts at the end of the outro card (with gentle 0.8s fade-in);
        # Projector reel SFX bridges the 5s film reel.
        mixed_audio = os.path.join(tmpdir, "mixed.m4a")
        v2_audio_start_sec = max(0.0, (n1 + reel_frames + outro_frames) / fps)
        delay_ms = int(round(v2_audio_start_sec * 1000))
        fade_out_st = max(0.0, (n1 - pre_fade_f) / fps)

        audio_cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-ss",
            f"{v1_start:.3f}",
            "-t",
            f"{(n1 + int(0.8 * fps)) / fps:.3f}",
            "-i",
            v1_path,
            "-ss",
            f"{v2_start:.3f}",
            "-t",
            f"{n2 / fps:.3f}",
            "-i",
            v2_path,
            "-i",
            sfx_wav,
            "-filter_complex",
            (
                f"[0:a]afade=t=out:st={fade_out_st:.3f}:d=1.35,volume=1.0[a0];"
                f"[1:a]afade=t=in:st=0:d=0.65,adelay={delay_ms}|{delay_ms},volume=1.0[a1];"
                f"[2:a]volume=0.88[a2];"
                f"[a0][a1][a2]amix=inputs=3:duration=longest:normalize=0,alimiter=limit=0.95[aout]"
            ),
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            f"{total_dur:.3f}",
            mixed_audio,
        ]
        subprocess.run(audio_cmd, check=True)

        video_cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{width}x{height}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-i",
            mixed_audio,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            "-shortest",
            out_path,
        ]
        proc = subprocess.Popen(video_cmd, stdin=subprocess.PIPE)
        assert proc.stdin is not None
        bar = SegmentProgress(out_path, total_frames)

        scroll_y = 0.0
        g_idx = 0

        # Part 1: Clip 1 tail (ramp into projector over last 0.6s)
        for i in range(n1):
            base = f1[i]
            if i >= n1 - pre_fade_f:
                u = (i - (n1 - pre_fade_f)) / pre_fade_f
                intensity = u ** 1.3
                flash = 0.85 * (u ** 4)
                scroll_y += 22.0 + 35.0 * intensity
                out_f = apply_vintage_projector(
                    base, intensity, flash, scroll_y, rng, vignette, leak1, leak2, scratches, g_idx, extra_jitter=u * 0.8
                )
            else:
                out_f = base
            proc.stdin.write(out_f.tobytes())
            g_idx += 1
            bar.update(g_idx)

        # Part 2: 5-second vintage film reel with exponentially accelerating photo cuts
        outro_bg_u8 = np.clip(outro_bg_base, 0, 255).astype(np.uint8)
        reel_elapsed = 0
        for p_idx, cnt in enumerate(photo_frames_counts):
            cur_photo = photos[p_idx]
            next_photo = photos[p_idx + 1] if p_idx + 1 < n_p else (outro_bg_u8 if has_outro else f2[0])
            zoom_dir = 1.0 if (p_idx % 2 == 0) else -1.0
            next_zoom_dir = -zoom_dir
            # Faster physical advance as cuts get shorter
            adv_frames = max(2, min(6, cnt // 3))

            for local_i in range(cnt):
                prog = local_i / max(1, cnt - 1)
                reel_prog = reel_elapsed / max(1, reel_frames - 1)
                # Entry flash on first photo, exit flash burn on very last photo, gentle flash on each slide change
                flash = 0.0
                extra_j = 0.25 * (reel_prog ** 1.5)
                if p_idx == 0 and local_i < 8:
                    flash = max(flash, 0.85 * (1.0 - local_i / 8.0))
                if local_i < min(4, cnt):
                    flash = max(flash, 0.30 * (1.0 - local_i / max(1, min(4, cnt))))
                    extra_j = max(extra_j, 0.45 * (1.0 - local_i / max(1, min(4, cnt))))

                if local_i >= cnt - adv_frames:
                    # Physical upward film advance into next frame!
                    ap = (local_i - (cnt - adv_frames) + 1) / (adv_frames + 1)
                    prev_r = prep_photo_frame(cur_photo, width, height, prog, zoom_dir)
                    next_r = prep_photo_frame(next_photo, width, height, 0.0, next_zoom_dir) if p_idx + 1 < n_p else next_photo
                    base = vertical_film_advance(prev_r, next_r, ap)
                    scroll_y += 55.0 + 45.0 * reel_prog
                    extra_j = max(extra_j, 0.85)
                    if p_idx == n_p - 1:
                        flash = max(flash, 1.05 * ap)
                    else:
                        flash = max(flash, 0.36 * math.sin(ap * math.pi))
                else:
                    base = prep_photo_frame(cur_photo, width, height, prog, zoom_dir)
                    scroll_y += 18.0 + 36.0 * (reel_prog ** 1.4)

                out_f = apply_vintage_projector(
                    base, 1.0, flash, scroll_y, rng, vignette, leak1, leak2, scratches, g_idx, extra_jitter=extra_j
                )

                # Composite calligraphic text smoothly onto the film reel with subtle film jitter
                if t1_layer is not None or t2_layer is not None:
                    rt = reel_elapsed / fps
                    # Line 1 fades in 0.35s->1.05s; Line 2 fades in 1.25s->1.95s; both fade out gently before final flash
                    fade_out_st = max(2.6, reel_dur_actual - 0.85)
                    fade_out_end = max(fade_out_st + 0.45, reel_dur_actual - 0.20)

                    def text_opacity(t_in_s: float, t_in_e: float) -> float:
                        if rt < t_in_s or rt > fade_out_end:
                            return 0.0
                        if rt < t_in_e:
                            u = (rt - t_in_s) / (t_in_e - t_in_s)
                            return u * u * (3.0 - 2.0 * u)
                        if rt > fade_out_st:
                            u = (fade_out_end - rt) / (fade_out_end - fade_out_st)
                            return u * u * (3.0 - 2.0 * u)
                        return 1.0

                    op1 = text_opacity(0.35, 1.05) if t1_layer is not None else 0.0
                    op2 = text_opacity(1.25, 1.95) if t2_layer is not None else 0.0
                    max_op = max(op1, op2)
                    if max_op > 0.005:
                        f_flt = out_f.astype(np.float32)
                        # Gentle dark scrim behind text area for cinematic legibility
                        f_flt *= 1.0 - 0.32 * max_op * scrim_mask
                        # Tiny 1-2px projector gate weave on the text so it feels printed onto the film
                        tx = int(round(rng.uniform(-1.5, 1.5)))
                        ty = int(round(rng.uniform(-1.5, 1.5)))
                        for layer, op in ((t1_layer, op1), (t2_layer, op2)):
                            if layer is not None and op > 0.005:
                                tbgr, talpha = layer
                                if tx != 0 or ty != 0:
                                    tbgr = np.roll(np.roll(tbgr, tx, axis=1), ty, axis=0)
                                    talpha = np.roll(np.roll(talpha, tx, axis=1), ty, axis=0)
                                a = talpha * op * (0.94 + 0.06 * math.sin(g_idx * 1.1))
                                f_flt = f_flt * (1.0 - a) + tbgr * a
                        out_f = np.clip(f_flt, 0, 255).astype(np.uint8)

                proc.stdin.write(out_f.tobytes())
                g_idx += 1
                reel_elapsed += 1
                bar.update(g_idx)

        # Part 2.5: Optional serene starfield outro caption card after film reel peak
        if has_outro:
            for oi in range(outro_frames):
                ot = oi / fps
                bg = outro_bg_base.copy()
                # Soft drifting stars
                for sx, sy, sr_px, sb, svy, sph in zip(stars_x, stars_y, stars_r, stars_b, stars_vy, stars_phase):
                    cy_s = int((sy + svy * oi) % height)
                    cx_s = int(sx)
                    tw = 0.65 + 0.35 * math.sin(ot * 2.4 + sph)
                    val = sb * tw
                    cv2.circle(bg, (cx_s, cy_s), int(sr_px), (val, val * 0.94, val * 0.88), -1, cv2.LINE_AA)

                # Residual warm-white film flash fading out over first 0.55s of outro card
                if ot < 0.55:
                    u_fl = 1.0 - (ot / 0.55)
                    bg += np.array([210.0, 232.0, 255.0], dtype=np.float32) * (1.05 * (u_fl ** 2.6))

                # Subtle fine grain to keep continuity with film reel
                gh, gw = height // 3, width // 3
                sg = rng.normal(0.0, 4.5, (gh, gw)).astype(np.float32)
                bg += cv2.resize(sg, (width, height), interpolation=cv2.INTER_LINEAR)[:, :, None]

                # Smooth text fade-in & fade-out
                def outro_op(t_s: float, t_e: float, t_out_s: float, t_out_e: float) -> float:
                    if ot < t_s or ot > t_out_e:
                        return 0.0
                    if ot < t_e:
                        u = (ot - t_s) / (t_e - t_s)
                        return u * u * (3.0 - 2.0 * u)
                    if ot > t_out_s:
                        u = (t_out_e - ot) / (t_out_e - t_out_s)
                        return u * u * (3.0 - 2.0 * u)
                    return 1.0

                op_o1 = outro_op(0.35, 1.00, outro_dur - 0.75, outro_dur - 0.10) if o1_layer is not None else 0.0
                op_o2 = outro_op(0.95, 1.65, outro_dur - 0.75, outro_dur - 0.10) if o2_layer is not None else 0.0
                for layer, op in ((o1_layer, op_o1), (o2_layer, op_o2)):
                    if layer is not None and op > 0.005:
                        tbgr, talpha = layer
                        a = talpha * op
                        bg = bg * (1.0 - a) + tbgr * a

                # Gentle cross-dissolve into clip 2's first frame on the very last 0.35s
                if ot > outro_dur - 0.35:
                    u_d = (ot - (outro_dur - 0.35)) / 0.35
                    u_d = u_d * u_d * (3.0 - 2.0 * u_d)
                    bg = bg * (1.0 - u_d) + f2[0].astype(np.float32) * u_d

                out_f = np.clip(bg, 0, 255).astype(np.uint8)
                proc.stdin.write(out_f.tobytes())
                g_idx += 1
                bar.update(g_idx)

        # Part 3: Clip 2 head
        for i in range(n2):
            base = f2[i]
            if not has_outro and i < post_fade_f:
                u = 1.0 - (i / post_fade_f)
                intensity = u ** 1.4
                flash = 1.05 * (u ** 3.5)
                scroll_y += 22.0 + 35.0 * intensity
                out_f = apply_vintage_projector(
                    base, intensity, flash, scroll_y, rng, vignette, leak1, leak2, scratches, g_idx, extra_jitter=u * 0.6
                )
            else:
                out_f = base
            proc.stdin.write(out_f.tobytes())
            g_idx += 1
            bar.update(g_idx)

        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg exited with code {ret}")

    print(f"Saved: {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a vintage film-reel transition preview.")
    parser.add_argument("--v1", required=True)
    parser.add_argument("--v2", required=True)
    parser.add_argument("--photos", nargs="+", required=True)
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--reel-dur", type=float, default=5.0)
    parser.add_argument("--outro-dur", type=float, default=3.8)
    parser.add_argument("--font", default=None)
    parser.add_argument("--text-line1", default="")
    parser.add_argument("--text-line2", default="")
    parser.add_argument("--outro-line1", default="")
    parser.add_argument("--outro-line2", default="")
    args = parser.parse_args()

    build_reel_preview(
        args.v1,
        args.v2,
        args.photos,
        args.output,
        reel_dur=args.reel_dur,
        outro_dur=args.outro_dur,
        font_path=args.font,
        text_line1=args.text_line1,
        text_line2=args.text_line2,
        outro_line1=args.outro_line1,
        outro_line2=args.outro_line2,
    )


if __name__ == "__main__":
    main()
