"""Generate a standalone vintage film-projector flashback transition video (1080p 60fps, H.264 + AAC)."""

import argparse
import math
import os
import sys
import subprocess
import tempfile
import wave

import cv2
import numpy as np


def generate_audio(wav_path: str, duration: float, sr: int = 44100) -> None:
    """Synthesize vintage 16mm/35mm projector mechanical chatter, vinyl crackle, and flashback whooshes."""
    rng = np.random.default_rng(42)
    n_samples = int(duration * sr)
    t = np.linspace(0.0, duration, n_samples, endpoint=False)

    # 1. Warm projector motor hum (low-frequency harmonics)
    hum = (
        0.045 * np.sin(2 * np.pi * 58.0 * t)
        + 0.025 * np.sin(2 * np.pi * 116.0 * t)
        + 0.015 * np.sin(2 * np.pi * 174.0 * t)
    )

    # 2. Mechanical sprocket shutter clicks (~18 -> 24 Hz spin-up, then steady)
    click_track = np.zeros(n_samples, dtype=np.float64)
    phase = 0.0
    cur_t = 0.0
    while cur_t < duration:
        # Spin up in the first 0.6s, accelerate slightly during flashback, slow slightly at tail
        if cur_t < 0.6:
            rate = 12.0 + (22.0 - 12.0) * (cur_t / 0.6)
        elif cur_t < duration - 0.8:
            rate = 24.0 + 4.0 * math.sin(cur_t * 3.0)
        else:
            rate = 22.0 - 8.0 * ((cur_t - (duration - 0.8)) / 0.8)
        idx = int(cur_t * sr)
        click_len = min(int(0.014 * sr), n_samples - idx)
        if click_len > 0:
            ct = np.linspace(0.0, click_len / sr, click_len, endpoint=False)
            env = np.exp(-ct * 320.0)
            burst = (
                0.55 * np.sin(2 * np.pi * (420.0 + rng.uniform(-35, 35)) * ct)
                + 0.45 * rng.normal(0.0, 0.45, click_len)
            ) * env
            click_track[idx : idx + click_len] += burst * rng.uniform(0.14, 0.22)
        cur_t += 1.0 / max(rate, 6.0)

    # 3. Film surface hiss & crackle
    hiss = rng.normal(0.0, 0.018, n_samples)
    # Simple 1-pole lowpass on hiss for warm tape/optical-track feel
    crackle = np.zeros(n_samples, dtype=np.float64)
    n_pops = int(duration * 38)
    pop_positions = rng.integers(0, n_samples - 30, size=n_pops)
    for pos in pop_positions:
        plen = int(rng.integers(4, 24))
        crackle[pos : pos + plen] += rng.normal(0.0, rng.uniform(0.06, 0.18), plen) * np.exp(
            -np.linspace(0, 4, plen)
        )

    # 4. Flashback light-burn / reel-flash whooshes aligned with visual flash peaks
    whoosh = np.zeros(n_samples, dtype=np.float64)
    flash_times = [0.75, 1.55, 2.30, 3.05, 3.65]
    for ft in flash_times:
        sigma = 0.14 if ft < 3.5 else 0.28
        env = np.exp(-0.5 * ((t - ft) / sigma) ** 2)
        # Band-limited noise + rising pitch sweep
        sweep = np.sin(2 * np.pi * (140.0 + 180.0 * env) * t) * 0.06
        noise_w = rng.normal(0.0, 0.10, n_samples)
        # Smooth noise slightly with moving average
        kernel = np.ones(15) / 15.0
        noise_w = np.convolve(noise_w, kernel, mode="same")
        whoosh += env * (noise_w + sweep)

    mix = hum + click_track + hiss + crackle + whoosh

    # Fade in 0.25s, fade out 0.75s
    fade_in = int(0.25 * sr)
    fade_out = int(0.75 * sr)
    mix[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    mix[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)

    # Normalize gently and convert to stereo int16 with subtle stereo width
    peak = np.max(np.abs(mix)) + 1e-9
    mix = mix / peak * 0.72
    left = np.clip(mix + rng.normal(0.0, 0.004, n_samples), -1.0, 1.0)
    right = np.clip(mix + rng.normal(0.0, 0.004, n_samples), -1.0, 1.0)
    stereo = np.stack([left, right], axis=1)
    pcm = (stereo * 32767).astype(np.int16)

    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def make_vignette(w: int, h: int) -> np.ndarray:
    y, x = np.ogrid[:h, :w]
    cx, cy = w / 2.0, h / 2.0
    nx = (x - cx) / (w * 0.55)
    ny = (y - cy) / (h * 0.58)
    r2 = nx * nx + ny * ny
    vig = np.clip(1.0 - 0.52 * r2, 0.12, 1.0).astype(np.float32)
    return vig[:, :, None]


def make_light_leak_field(w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    """Precompute two organic warm light-leak spatial masks (left/right amber burn)."""
    y, x = np.mgrid[:h, :w].astype(np.float32)
    nx = x / w
    ny = y / h
    leak_a = np.exp(-(((nx - 0.18) / 0.32) ** 2 + ((ny - 0.45) / 0.55) ** 2))
    leak_b = np.exp(-(((nx - 0.82) / 0.35) ** 2 + ((ny - 0.55) / 0.50) ** 2))
    return leak_a[:, :, None], leak_b[:, :, None]


def draw_sprockets(frame: np.ndarray, scroll_y: float, strip_w: int = 118) -> None:
    """Draw 35mm dark film borders and moving rounded sprocket holes on both sides."""
    h, w, _ = frame.shape
    # Dark borders
    frame[:, :strip_w] = (frame[:, :strip_w] * 0.14).astype(np.uint8)
    frame[:, w - strip_w :] = (frame[:, w - strip_w :] * 0.14).astype(np.uint8)

    # Subtle edge separator line
    frame[:, strip_w : strip_w + 3] = np.clip(frame[:, strip_w : strip_w + 3].astype(np.int16) - 35, 0, 255).astype(
        np.uint8
    )
    frame[:, w - strip_w - 3 : w - strip_w] = np.clip(
        frame[:, w - strip_w - 3 : w - strip_w].astype(np.int16) - 35, 0, 255
    ).astype(np.uint8)

    pitch = 135
    hole_w, hole_h = 54, 38
    offset = int(scroll_y) % pitch

    for y0 in range(-pitch + offset, h + pitch, pitch):
        y1 = y0 + hole_h
        if y1 < 0 or y0 >= h:
            continue
        for x_center in (strip_w // 2, w - strip_w // 2):
            x0 = x_center - hole_w // 2
            x1 = x_center + hole_w // 2
            cv2.rectangle(
                frame,
                (x0, y0),
                (x1, y1),
                (215, 224, 232),
                thickness=-1,
                lineType=cv2.LINE_AA,
            )
            # Soft warm inner shade
            cv2.rectangle(
                frame,
                (x0 + 3, y0 + 3),
                (x1 - 3, y1 - 3),
                (238, 242, 245),
                thickness=-1,
                lineType=cv2.LINE_AA,
            )


def generate_video(output_path: str, duration: float = 4.5, width: int = 1920, height: int = 1080, fps: int = 60) -> None:
    rng = np.random.default_rng(2026)
    total_frames = int(duration * fps)
    vignette = make_vignette(width, height)
    leak_a, leak_b = make_light_leak_field(width, height)

    # Persistent drifting scratches
    scratches = [
        {"x": rng.uniform(160, width - 160), "vx": rng.uniform(-1.2, 1.2), "alpha": rng.uniform(0.18, 0.45), "w": int(rng.choice([1, 1, 2]))}
        for _ in range(7)
    ]

    # Flashback pulse timings (seconds)
    flash_peaks = [
        (0.75, 0.11, 0.85, "warm"),
        (1.55, 0.09, 0.95, "white"),
        (2.30, 0.10, 0.90, "amber"),
        (3.05, 0.09, 1.00, "warm"),
        (3.65, 0.24, 1.15, "burn"),
    ]

    _script_dir = os.path.dirname(os.path.abspath(__file__))
    if _script_dir not in sys.path:
        sys.path.insert(0, _script_dir)
    from lib import SegmentProgress, get_ffmpeg

    ffmpeg_exe = get_ffmpeg()

    with tempfile.TemporaryDirectory() as tmpdir:
        wav_path = os.path.join(tmpdir, "audio.wav")
        generate_audio(wav_path, duration)

        cmd = [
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
            wav_path,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-shortest",
            output_path,
        ]

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        assert proc.stdin is not None
        prog = SegmentProgress(output_path, total_frames)

        scroll_y = 0.0
        # Work on half-res grain and upscale for authentic organic 35mm grain size
        gw, gh = width // 3, height // 3

        for i in range(total_frames):
            t = i / fps

            # Film transport speed (accelerates at start, surges on flashback pulses)
            speed = 24.0 if t > 0.5 else 10.0 + 28.0 * t
            flash_energy = 0.0
            leak_warm = 0.0
            leak_white = 0.0
            for pt, sigma, amp, kind in flash_peaks:
                val = amp * math.exp(-0.5 * ((t - pt) / sigma) ** 2)
                flash_energy += val
                if kind in ("warm", "amber", "burn"):
                    leak_warm += val
                if kind in ("white", "burn"):
                    leak_white += val

            scroll_y += speed + flash_energy * 42.0

            # Base warm sepia/charcoal projector light with authentic bulb flicker
            flicker = 1.0 + 0.14 * math.sin(t * 47.0) + rng.uniform(-0.10, 0.10)
            base_luma = (42.0 + 16.0 * math.sin(t * 1.9)) * flicker
            # BGR warm vintage tone
            canvas = np.empty((height, width, 3), dtype=np.float32)
            canvas[:, :, 0] = base_luma * 0.72  # B
            canvas[:, :, 1] = base_luma * 0.90  # G
            canvas[:, :, 2] = base_luma * 1.08  # R

            # Subtle projector optical hotspot in center
            cx_shift = int(rng.uniform(-5, 5))
            cy_shift = int(rng.uniform(-6, 6))
            canvas *= vignette

            # Organic film grain
            small_grain = rng.normal(0.0, 15.0 + flash_energy * 8.0, (gh, gw)).astype(np.float32)
            grain = cv2.resize(small_grain, (width, height), interpolation=cv2.INTER_LINEAR)
            canvas += grain[:, :, None]

            # Subtle horizontal film frame divider bar sweeping through during rapid flashback
            if flash_energy > 0.25 or (i % 19 == 0 and 0.6 < t < 3.6):
                bar_y = int((scroll_y * 2.1) % height)
                bar_h = int(16 + flash_energy * 26)
                y0 = max(0, bar_y - bar_h // 2)
                y1 = min(height, bar_y + bar_h // 2)
                canvas[y0:y1, :, :] *= 0.15

            # Faint vintage film-leader reticle / crosshair flashes briefly during transitions
            if 0.65 < t < 3.45 and (flash_energy > 0.18 or (i % 24 < 3)):
                ret_alpha = min(0.45, 0.16 + flash_energy * 0.25)
                overlay = np.zeros((height, width, 3), dtype=np.float32)
                cx, cy = width // 2 + cx_shift, height // 2 + cy_shift
                cv2.circle(overlay, (cx, cy), 310, (165, 195, 220), 2, cv2.LINE_AA)
                cv2.circle(overlay, (cx, cy), 255, (145, 175, 200), 1, cv2.LINE_AA)
                cv2.line(overlay, (cx - 420, cy), (cx + 420, cy), (150, 180, 205), 1, cv2.LINE_AA)
                cv2.line(overlay, (cx, cy - 360), (cx, cy + 360), (150, 180, 205), 1, cv2.LINE_AA)
                # Rotating radar sweep line like classic SMPTE leader
                ang = t * 5.2
                ex = int(cx + 310 * math.cos(ang))
                ey = int(cy + 310 * math.sin(ang))
                cv2.line(overlay, (cx, cy), (ex, ey), (190, 215, 235), 2, cv2.LINE_AA)
                canvas += overlay * ret_alpha

            # Warm amber/orange film light leaks & flash burns
            if leak_warm > 0.02:
                w_a = 0.5 + 0.5 * math.sin(t * 4.2)
                w_b = 1.0 - w_a
                leak_mask = leak_a * (0.45 + 0.75 * w_a) + leak_b * (0.45 + 0.75 * w_b)
                # BGR amber-orange burn
                burn_color = np.array([35.0, 125.0, 255.0], dtype=np.float32)
                canvas += leak_mask * burn_color * (leak_warm * 1.15)

            if leak_white > 0.02:
                # Overexposed film flash
                flash_color = np.array([210.0, 232.0, 250.0], dtype=np.float32)
                canvas += flash_color * (leak_white * 0.72)

            # Vertical scratches
            for s in scratches:
                s["x"] += s["vx"] + rng.uniform(-0.8, 0.8)
                if s["x"] < 150 or s["x"] > width - 150:
                    s["x"] = rng.uniform(160, width - 160)
                if rng.random() < 0.72:
                    sx = int(s["x"])
                    color_delta = 85.0 * s["alpha"] if rng.random() < 0.65 else -55.0 * s["alpha"]
                    canvas[:, sx : sx + s["w"], :] += color_delta

            # Random dust specks and tiny hair fibers
            for _ in range(int(rng.integers(5, 16))):
                dx = int(rng.integers(140, width - 140))
                dy = int(rng.integers(20, height - 20))
                rad = int(rng.choice([1, 1, 2, 3]))
                val = 210.0 if rng.random() < 0.45 else 10.0
                cv2.circle(canvas, (dx, dy), rad, (val, val, val), -1)
            if rng.random() < 0.22:
                hx = int(rng.integers(200, width - 200))
                hy = int(rng.integers(100, height - 100))
                pts = np.array(
                    [[hx, hy], [hx + rng.integers(-18, 18), hy + rng.integers(-18, 18)], [hx + rng.integers(-30, 30), hy + rng.integers(-30, 30)]],
                    dtype=np.int32,
                )
                cv2.polylines(canvas, [pts], False, (15, 15, 15), 1, cv2.LINE_AA)

            # Gate weave (subtle vertical/horizontal jitter)
            if abs(cx_shift) > 0 or abs(cy_shift) > 0:
                M = np.float32([[1, 0, cx_shift * 0.5], [0, 1, cy_shift * 0.6]])
                canvas = cv2.warpAffine(canvas, M, (width, height), borderMode=cv2.BORDER_REPLICATE)

            # Global fade-in (0.35s) and smooth fade-out to black (last 0.65s)
            if t < 0.35:
                canvas *= t / 0.35
            elif t > duration - 0.65:
                rem = max(0.0, (duration - t) / 0.65)
                canvas *= rem * rem

            frame_u8 = np.clip(canvas, 0, 255).astype(np.uint8)
            draw_sprockets(frame_u8, scroll_y)
            # Re-apply fade-out to sprockets on very last 0.45s so it exits cleanly to black
            if t > duration - 0.45:
                rem = max(0.0, (duration - t) / 0.45)
                frame_u8 = (frame_u8.astype(np.float32) * (rem * rem)).astype(np.uint8)

            proc.stdin.write(frame_u8.tobytes())
            prog.update(i + 1)

        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg exited with code {ret}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate vintage film projector flashback transition video.")
    parser.add_argument("-o", "--output", required=True, help="Output MP4 file path")
    parser.add_argument("-d", "--duration", type=float, default=4.5, help="Duration in seconds (default: 4.5)")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--fps", type=int, default=60)
    args = parser.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    generate_video(args.output, duration=args.duration, width=args.width, height=args.height, fps=args.fps)
    print(f"Generated: {args.output}")


if __name__ == "__main__":
    main()
