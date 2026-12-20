"""Render a preview clip joining the tail of clip1 and head of clip2 with a vintage film-projector jitter & flicker overlay transition."""

import argparse
import math
import os
import sys
import subprocess
import tempfile
import wave

import cv2
import numpy as np


def generate_transition_sfx(wav_path: str, total_dur: float, t_start: float, t_dur: float, sr: int = 44100) -> None:
    """Synthesize vintage projector mechanical rattle, shutter flicker clicks, and flash swoop SFX aligned to [t_start, t_start+t_dur]."""
    rng = np.random.default_rng(7153)
    n_samples = int(total_dur * sr)
    sfx = np.zeros(n_samples, dtype=np.float64)

    s0 = int(t_start * sr)
    n_tr = int(t_dur * sr)
    s1 = min(n_samples, s0 + n_tr)
    n_tr = s1 - s0
    t = np.linspace(0.0, n_tr / sr, n_tr, endpoint=False)

    # Envelope: fast ramp-in, strong middle, smooth tail
    env = np.ones(n_tr, dtype=np.float64)
    fi = int(0.20 * sr)
    fo = int(0.55 * sr)
    env[:fi] = np.linspace(0.0, 1.0, fi)
    env[-fo:] = np.linspace(1.0, 0.0, fo) ** 1.5

    # 1. Crisp vintage projector sprocket chatter (~24-30 clicks/sec, faster near center cut)
    clicks = np.zeros(n_tr, dtype=np.float64)
    cur_t = 0.0
    mid = t_dur * 0.52
    while cur_t < t_dur:
        proximity = math.exp(-((cur_t - mid) / 0.45) ** 2)
        rate = 20.0 + 14.0 * proximity
        idx = int(cur_t * sr)
        clen = min(int(0.011 * sr), n_tr - idx)
        if clen > 0:
            ct = np.linspace(0.0, clen / sr, clen, endpoint=False)
            cenv = np.exp(-ct * 420.0)
            burst = (
                0.50 * np.sin(2 * np.pi * (520.0 + rng.uniform(-60, 60)) * ct)
                + 0.30 * np.sin(2 * np.pi * (1280.0 + rng.uniform(-120, 120)) * ct)
                + 0.50 * rng.normal(0.0, 0.55, clen)
            ) * cenv
            clicks[idx : idx + clen] += burst * (0.20 + 0.16 * proximity) * rng.uniform(0.8, 1.2)
        cur_t += 1.0 / rate

    # 2. Projector motor hum + optical crackle
    hum = 0.04 * np.sin(2 * np.pi * 62.0 * t) + 0.02 * np.sin(2 * np.pi * 124.0 * t)
    crackle = rng.normal(0.0, 0.018, n_tr)
    for pos in rng.integers(0, max(1, n_tr - 20), size=int(t_dur * 45)):
        plen = int(rng.integers(4, 18))
        crackle[pos : pos + plen] += rng.normal(0.0, 0.16, plen) * np.exp(-np.linspace(0, 4, plen))

    # 3. Sharp flash-cut impact & whoosh right at the cut point (mid)
    cut_env = np.exp(-0.5 * ((t - mid) / 0.14) ** 2)
    whoosh_noise = rng.normal(0.0, 0.24, n_tr)
    whoosh_noise = np.convolve(whoosh_noise, np.ones(11) / 11.0, mode="same")
    # Short mechanical shutter snap right at cut
    snap = np.exp(-0.5 * ((t - mid) / 0.025) ** 2) * np.sin(2 * np.pi * 240.0 * t) * 0.28
    whoosh = cut_env * whoosh_noise + snap

    tr_mix = (clicks + hum + crackle + whoosh) * env
    peak = np.max(np.abs(tr_mix)) + 1e-9
    tr_mix = tr_mix / peak * 0.78

    sfx[s0:s1] = tr_mix
    left = np.clip(sfx, -1.0, 1.0)
    right = np.clip(sfx, -1.0, 1.0)
    pcm = (np.stack([left, right], axis=1) * 32767).astype(np.int16)

    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def extract_frames(ffmpeg_exe: str, video_path: str, start_sec: float, duration_sec: float, w: int, h: int, fps: int) -> list[np.ndarray]:
    """Decode a segment of a video into BGR frames at exact (w, h, fps)."""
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
    nx = (x - w / 2.0) / (w * 0.52)
    ny = (y - h / 2.0) / (h * 0.54)
    vig = np.clip(1.0 - 0.58 * (nx * nx + ny * ny), 0.15, 1.0).astype(np.float32)
    return vig[:, :, None]


def make_leak_masks(w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    y, x = np.mgrid[:h, :w].astype(np.float32)
    nx, ny = x / w, y / h
    m1 = np.exp(-(((nx - 0.15) / 0.34) ** 2 + ((ny - 0.42) / 0.55) ** 2))[:, :, None]
    m2 = np.exp(-(((nx - 0.85) / 0.36) ** 2 + ((ny - 0.58) / 0.52) ** 2))[:, :, None]
    return m1, m2


def apply_projector_effect(
    frame_u8: np.ndarray,
    intensity: float,
    flash: float,
    scroll_y: float,
    rng: np.random.Generator,
    vignette: np.ndarray,
    leak1: np.ndarray,
    leak2: np.ndarray,
    frame_idx: int,
) -> np.ndarray:
    """Apply authentic vintage film-projector jitter, vertical film roll, flicker, scratches, sprockets, and warm light-burn overlay."""
    h, w, _ = frame_u8.shape
    img = frame_u8.astype(np.float32)

    # 1. Mechanical gate jitter & vertical film-slip roll near peak intensity
    jx = rng.uniform(-16.0, 16.0) * (intensity ** 1.3)
    jy = rng.uniform(-24.0, 24.0) * (intensity ** 1.2)
    # Occasional vertical frame-jump (classic projector slip)
    if intensity > 0.55 and rng.random() < 0.38:
        slip = int(rng.choice([-1, 1]) * rng.uniform(70, 260) * intensity)
        img = np.roll(img, slip, axis=0)
        # Draw dark horizontal film frame-line bar at the wrap boundary
        bar_y = slip % h
        y0, y1 = max(0, bar_y - 14), min(h, bar_y + 14)
        img[y0:y1, :, :] *= 0.10

    M = np.float32([[1, 0, jx], [0, 1, jy]])
    img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_WRAP)

    # 2. Subtle chromatic aberration / vintage RGB split on high jitter
    if intensity > 0.30:
        shift = max(1, int(round(6.0 * intensity)))
        img[:, :, 2] = np.roll(img[:, :, 2], shift, axis=1)   # R right
        img[:, :, 0] = np.roll(img[:, :, 0], -shift, axis=1)  # B left

    # 3. Warm vintage sepia/desaturated shift proportional to intensity
    gray = (0.114 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.299 * img[:, :, 2])[:, :, None]
    sepia = np.concatenate([gray * 0.78, gray * 0.96, np.clip(gray * 1.14, 0, 255)], axis=2)
    sepia_mix = 0.55 * intensity
    img = img * (1.0 - sepia_mix) + sepia * sepia_mix

    # 4. Strobe shutter flicker (brightness jumps up & down rapidly)
    strobe = 1.0 + intensity * (0.28 * math.sin(frame_idx * 1.7) + rng.uniform(-0.32, 0.22))
    # Brief dark shutter frames right during rapid transition
    if intensity > 0.65 and rng.random() < 0.16:
        strobe *= 0.25
    img *= max(0.12, strobe)

    # 5. Vignette blend
    img = img * (1.0 - 0.75 * intensity + 0.75 * intensity * vignette)

    # 6. Organic 35mm film grain
    gh, gw = h // 3, w // 3
    small_g = rng.normal(0.0, 26.0 * intensity, (gh, gw)).astype(np.float32)
    grain = cv2.resize(small_g, (w, h), interpolation=cv2.INTER_LINEAR)
    img += grain[:, :, None]

    # 7. Vertical film scratches & dust specks
    for _ in range(int(3 + 8 * intensity)):
        sx = int(rng.integers(100, w - 100))
        sw = int(rng.choice([1, 1, 2]))
        delta = rng.uniform(55, 130) * intensity if rng.random() < 0.65 else -rng.uniform(45, 95) * intensity
        img[:, sx : sx + sw, :] += delta

    for _ in range(int(6 + 18 * intensity)):
        dx = int(rng.integers(90, w - 90))
        dy = int(rng.integers(15, h - 15))
        r = int(rng.choice([1, 2, 3]))
        c = 230.0 if rng.random() < 0.5 else 15.0
        cv2.circle(img, (dx, dy), r, (c, c, c), -1)

    # 8. Warm amber-orange light leak + overexposed white flash burn (Screen-like additive)
    if intensity > 0.20 or flash > 0.05:
        w1 = 0.5 + 0.5 * math.sin(frame_idx * 0.23)
        leak_field = leak1 * (0.4 + 0.8 * w1) + leak2 * (1.2 - 0.8 * w1)
        amber = np.array([30.0, 125.0, 255.0], dtype=np.float32)
        img += leak_field * amber * (0.55 * intensity + 0.95 * flash)

    if flash > 0.02:
        warm_white = np.array([215.0, 236.0, 255.0], dtype=np.float32)
        img += warm_white * (flash * 0.88)

    out = np.clip(img, 0, 255).astype(np.uint8)

    # 9. Semi-transparent 35mm film sprocket borders fading in/out with intensity
    if intensity > 0.15:
        strip_w = int(96 * min(1.0, intensity * 1.35))
        if strip_w > 12:
            border_alpha = min(0.88, intensity * 1.1)
            out[:, :strip_w] = (out[:, :strip_w] * (1.0 - border_alpha)).astype(np.uint8)
            out[:, w - strip_w :] = (out[:, w - strip_w :] * (1.0 - border_alpha)).astype(np.uint8)
            pitch = 132
            hole_w = max(14, int(strip_w * 0.46))
            hole_h = 34
            offset = int(scroll_y) % pitch
            hole_val = int(230 * border_alpha)
            for y0 in range(-pitch + offset, h + pitch, pitch):
                y1 = y0 + hole_h
                if y1 < 0 or y0 >= h:
                    continue
                for xc in (strip_w // 2, w - strip_w // 2):
                    cv2.rectangle(out, (xc - hole_w // 2, y0), (xc + hole_w // 2, y1), (hole_val, hole_val, hole_val), -1)

    return out


def build_preview(
    v1_path: str,
    v2_path: str,
    out_path: str,
    v1_start: float = 266.0,
    v1_dur: float = 6.2,
    v2_start: float = 0.0,
    v2_dur: float = 8.5,
    overlap_sec: float = 1.6,
    tr_pre_sec: float = 0.7,
    tr_post_sec: float = 0.7,
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
) -> None:
    _script_dir = os.path.dirname(os.path.abspath(__file__))
    if _script_dir not in sys.path:
        sys.path.insert(0, _script_dir)
    from lib import SegmentProgress, get_ffmpeg

    ffmpeg_exe = get_ffmpeg()

    print("Decoding clip 1 tail...")
    f1 = extract_frames(ffmpeg_exe, v1_path, v1_start, v1_dur, width, height, fps)
    print(f"Clip 1 frames: {len(f1)}")
    print("Decoding clip 2 head...")
    f2 = extract_frames(ffmpeg_exe, v2_path, v2_start, v2_dur, width, height, fps)
    print(f"Clip 2 frames: {len(f2)}")

    n1, n2 = len(f1), len(f2)
    ov = min(int(overlap_sec * fps), n1 - 10, n2 - 10)
    pre = int(tr_pre_sec * fps)
    post = int(tr_post_sec * fps)

    total_frames = n1 + n2 - ov
    total_dur = total_frames / fps
    ov_start = n1 - ov
    ov_end = n1
    cut_frame = ov_start + int(ov * 0.52)
    tr_start = max(0, ov_start - pre)
    tr_end = min(total_frames, ov_end + post)

    print(
        f"Total frames: {total_frames} ({total_dur:.2f}s) | "
        f"Transition window: {tr_start/fps:.2f}s -> {tr_end/fps:.2f}s | Cut at {cut_frame/fps:.2f}s"
    )

    vignette = make_vignette(width, height)
    leak1, leak2 = make_leak_masks(width, height)
    rng = np.random.default_rng(7153)

    with tempfile.TemporaryDirectory() as tmpdir:
        sfx_wav = os.path.join(tmpdir, "sfx.wav")
        generate_transition_sfx(sfx_wav, total_dur, tr_start / fps, (tr_end - tr_start) / fps)

        # Build mixed audio track via ffmpeg:
        # [0] clip1 audio [v1_start, v1_start + v1_dur] with fade out over overlap
        # [1] clip2 audio [v2_start, v2_start + v2_dur] delayed to ov_start with fade in over overlap
        # [2] projector transition SFX
        mixed_audio = os.path.join(tmpdir, "mixed.m4a")
        delay_ms = int(round((ov_start / fps) * 1000))
        fade_out_start = max(0.0, (n1 - ov) / fps)
        fade_dur = ov / fps

        audio_cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-ss",
            f"{v1_start:.3f}",
            "-t",
            f"{n1 / fps:.3f}",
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
                f"[0:a]afade=t=out:st={fade_out_start:.3f}:d={fade_dur:.3f},volume=1.0[a0];"
                f"[1:a]afade=t=in:st=0:d={fade_dur * 0.75:.3f},adelay={delay_ms}|{delay_ms},volume=1.0[a1];"
                f"[2:a]volume=0.85[a2];"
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

        # Encode video with overlaid projector transition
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
        prog = SegmentProgress(out_path, total_frames)

        scroll_y = 0.0
        for g in range(total_frames):
            # Pick base frame (with rapid flashback flicker alternation right around cut_frame)
            if g < ov_start:
                base = f1[g]
            elif g >= ov_end:
                base = f2[g - ov_start]
            else:
                idx1 = g
                idx2 = g - ov_start
                dist_cut = g - cut_frame
                if dist_cut < -14:
                    base = f1[idx1]
                elif dist_cut > 14:
                    base = f2[idx2]
                else:
                    # Rapid 2-frame vintage flashback strobe alternation between clip1 and clip2!
                    if dist_cut < 0:
                        base = f2[idx2] if ((g // 2) % 3 == 0) else f1[idx1]
                    else:
                        base = f1[idx1] if ((g // 2) % 4 == 0 and dist_cut < 8) else f2[idx2]

            if tr_start <= g < tr_end:
                # Smooth bell-shaped intensity peaking at cut_frame
                if g <= cut_frame:
                    u = (g - tr_start) / max(1, cut_frame - tr_start)
                    intensity = u ** 1.4
                else:
                    u = (tr_end - g) / max(1, tr_end - cut_frame)
                    intensity = u ** 1.5

                # Multi-pulse flash + strongest white/amber burn right on cut_frame
                dt = (g - cut_frame) / fps
                flash = (
                    1.15 * math.exp(-0.5 * (dt / 0.09) ** 2)
                    + 0.55 * math.exp(-0.5 * ((dt + 0.42) / 0.07) ** 2)
                    + 0.50 * math.exp(-0.5 * ((dt - 0.38) / 0.08) ** 2)
                )
                scroll_y += 28.0 + 48.0 * intensity
                out_frame = apply_projector_effect(
                    base, intensity, flash, scroll_y, rng, vignette, leak1, leak2, g
                )
            else:
                out_frame = base

            proc.stdin.write(out_frame.tobytes())
            prog.update(g + 1)

        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg exited with code {ret}")

    print(f"Saved preview: {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a projector-flicker transition preview between two videos.")
    parser.add_argument("--v1", required=True)
    parser.add_argument("--v2", required=True)
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--v1-start", type=float, default=266.0)
    parser.add_argument("--v1-dur", type=float, default=6.2)
    parser.add_argument("--v2-start", type=float, default=0.0)
    parser.add_argument("--v2-dur", type=float, default=8.5)
    args = parser.parse_args()

    build_preview(
        args.v1,
        args.v2,
        args.output,
        v1_start=args.v1_start,
        v1_dur=args.v1_dur,
        v2_start=args.v2_start,
        v2_dur=args.v2_dur,
    )


if __name__ == "__main__":
    main()
