"""Convert video files (e.g., HEVC/H.265, MOV, MKV, FLV) to universal H.264 + AAC MP4."""

import argparse
import os
import re
import subprocess
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from lib import SegmentProgress, get_ffmpeg, probe_duration


def convert_to_h264(
    input_path: str,
    output_path: str | None = None,
    crf: int = 18,
    preset: str = "medium",
    reencode_audio: bool = False,
) -> str:
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if output_path is None:
        base, _ = os.path.splitext(input_path)
        output_path = f"{base}_h264.mp4"

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    ffmpeg_exe = get_ffmpeg()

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
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        str(crf),
        "-preset",
        preset,
        "-movflags",
        "+faststart",
    ]

    if reencode_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.extend(["-c:a", "copy"])

    cmd.append(output_path)

    total_sec = probe_duration(input_path, ffmpeg_exe=ffmpeg_exe)
    print(f"Converting: {input_path} -> {output_path}", flush=True)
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

    print(f"Done: {output_path}", flush=True)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert video to universal H.264 MP4 (libx264 + yuv420p + faststart)."
    )
    parser.add_argument("input", help="Path to input video file")
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Path to output MP4 file (default: <input>_h264.mp4)",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=18,
        help="H.264 quality CRF value, lower is better (default: 18)",
    )
    parser.add_argument(
        "--preset",
        default="medium",
        help="x264 encoding preset: ultrafast, fast, medium, slow (default: medium)",
    )
    parser.add_argument(
        "--reencode-audio",
        action="store_true",
        help="Re-encode audio to AAC 192k instead of stream-copying",
    )
    args = parser.parse_args()

    try:
        convert_to_h264(
            args.input,
            output_path=args.output,
            crf=args.crf,
            preset=args.preset,
            reencode_audio=args.reencode_audio,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
