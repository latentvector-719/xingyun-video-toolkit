"""Convert and compress video files (e.g., 4K HEVC/H.265, MOV, MKV) to universal H.264 + AAC MP4."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from lib import SegmentProgress, get_ffmpeg, probe_duration


def _build_default_output_path(
    input_path: str,
    height: int | None = None,
    fps: float | int | None = None,
) -> str:
    base, _ = os.path.splitext(input_path)
    if height or fps:
        tag_parts = []
        if height:
            tag_parts.append(f"{height}p")
        if fps:
            fps_str = f"{int(fps)}" if float(fps).is_integer() else f"{fps:g}"
            tag_parts.append(f"{fps_str}" if height else f"{fps_str}fps")
        return f"{base}_{''.join(tag_parts)}.mp4"
    return f"{base}_h264.mp4"


def convert_to_h264(
    input_path: str,
    output_path: str | None = None,
    crf: int = 18,
    preset: str = "medium",
    reencode_audio: bool = False,
    *,
    height: int | None = None,
    fps: float | int | None = None,
    maxrate_kbps: int | None = None,
    audio_bitrate: str = "192k",
) -> str:
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if output_path is None:
        output_path = _build_default_output_path(input_path, height=height, fps=fps)

    abs_out = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(abs_out), exist_ok=True)
    ffmpeg_exe = get_ffmpeg()

    # Stage to native /tmp when writing across WSL DrvFS (/mnt/*) so +faststart
    # moov relocation happens on local ext4 SSD rather than over 9P I/O.
    use_local_stage = abs_out.startswith("/mnt/") and os.path.isdir("/tmp")
    stage_fd = None
    stage_path = abs_out
    if use_local_stage:
        stage_fd, stage_path = tempfile.mkstemp(prefix="xingyun_h264_", suffix=".mp4", dir="/tmp")
        os.close(stage_fd)

    vf_filters: list[str] = []
    if fps is not None and fps > 0:
        fps_val = f"{int(fps)}" if float(fps).is_integer() else f"{fps:g}"
        vf_filters.append(f"fps={fps_val}")
    if height is not None and height > 0:
        vf_filters.append(f"scale=-2:{int(height)}:flags=lanczos")

    cmd = [
        ffmpeg_exe,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostats",
        "-progress",
        "pipe:1",
        "-i",
        input_path,
    ]
    if vf_filters:
        cmd.extend(["-vf", ",".join(vf_filters)])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            str(crf),
            "-preset",
            preset,
        ]
    )
    if maxrate_kbps is not None and maxrate_kbps > 0:
        cmd.extend(["-maxrate", f"{int(maxrate_kbps)}k", "-bufsize", f"{int(maxrate_kbps) * 2}k"])

    cmd.extend(["-movflags", "+faststart"])

    if reencode_audio:
        cmd.extend(["-c:a", "aac", "-b:a", audio_bitrate])
    else:
        cmd.extend(["-c:a", "copy"])

    cmd.append(stage_path)

    total_sec = probe_duration(input_path, ffmpeg_exe=ffmpeg_exe)
    print(f"Converting: {input_path} -> {output_path}", flush=True)
    try:
        prog = SegmentProgress(output_path, total_sec if total_sec > 0 else 1.0, unit="s")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("out_time_us="):
                val = line.split("=", 1)[1]
                if val.isdigit() and total_sec > 0:
                    prog.update(int(val) / 1_000_000.0)
            elif line == "progress=end" and total_sec > 0:
                prog.update(total_sec)
        stderr_out = proc.stderr.read() if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg exited with code {ret}: {stderr_out.strip()}")

        if use_local_stage:
            print(f"Copying staged MP4 to target path: {output_path}", flush=True)
            shutil.copyfile(stage_path, abs_out)
    finally:
        if use_local_stage and os.path.exists(stage_path):
            try:
                os.remove(stage_path)
            except OSError:
                pass

    size_mb = os.path.getsize(abs_out) / (1024 * 1024)
    print(f"Done: {output_path} ({size_mb:.2f} MB)", flush=True)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert or compress video to universal H.264 MP4 (libx264 + yuv420p + faststart)."
    )
    parser.add_argument("input", help="Path to input video file")
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Path to output MP4 file (default: <input>_h264.mp4 or <input>_<height>p<fps>.mp4)",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=18,
        help="H.264 quality CRF value, lower is higher quality (default: 18; use 22-24 for compact size)",
    )
    parser.add_argument(
        "--preset",
        default="medium",
        help="x264 encoding preset: ultrafast, fast, medium, slow (default: medium)",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=None,
        help="Optional target vertical resolution in pixels (e.g. 1080 for 1080p, keeps aspect ratio via Lanczos)",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=None,
        help="Optional target frame rate (e.g. 30 or 60)",
    )
    parser.add_argument(
        "--maxrate",
        type=int,
        default=None,
        help="Optional VBV max video bitrate cap in kbps (e.g. 3200 sets -maxrate 3200k -bufsize 6400k)",
    )
    parser.add_argument(
        "--reencode-audio",
        action="store_true",
        help="Re-encode audio to AAC instead of stream-copying",
    )
    parser.add_argument(
        "--audio-bitrate",
        default="192k",
        help="AAC audio bitrate when --reencode-audio is enabled (default: 192k)",
    )
    args = parser.parse_args()

    try:
        convert_to_h264(
            args.input,
            output_path=args.output,
            crf=args.crf,
            preset=args.preset,
            reencode_audio=args.reencode_audio,
            height=args.height,
            fps=args.fps,
            maxrate_kbps=args.maxrate,
            audio_bitrate=args.audio_bitrate,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
