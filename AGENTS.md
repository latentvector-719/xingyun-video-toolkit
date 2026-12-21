# AGENTS.md

Concise operating rules for AI coding agents using **xingyun-video-toolkit** (Python 3.12 Video-as-Code engine).

## Environment & Commands

- **Runtime**: `.venv/bin/python` (Python 3.12 via `uv`, bundles FFmpeg via `imageio-ffmpeg`).
- **Setup**: `uv sync --python 3.12`
- **Smoke test** (run after editing `tools/`): `.venv/bin/python tests/test_smoke.py`
- **New project**: `.venv/bin/python tools/init_project.py <slug> --title "<Title>" --script render_main`
- **Inspect & verify framing**: `.venv/bin/python tools/inspect_video.py <video.mp4> --grid /tmp/sheet.jpg --cols 4 --rows 3`

## Repository Map

- `tools/lib/` — Shared engine (`incremental`, `ffmpeg_utils`, `media`, `fonts`, `compositing`, `audio_dsp`, `inpaint`, `spline_rig`, `cover_wall`). API index: `TOOLS.md`.
- `tools/` — Reusable CLIs (`init_project`, `inspect_video`, `convert_to_h264`, `render_srt_subtitles`, film transitions, `md_to_pdf`).
- `showcases/` — Parameterized templates runnable with `--draft` (no external assets required).
- `<project>/` — Isolated per-video workspace (`scripts/` & text `docs/` tracked; `raw/`, `assets/`, `output/` gitignored).

## Conventions

- **Probe hardware first**: Before heavy renders, detect CPU cores, RAM, and available hardware encoders (`lib.ffmpeg_utils.resolve_encoder` for QSV/VAAPI -> `libx264`/`libx265`) to pick `--workers` and encoder.
- **Incremental & multi-core**: Default to `IncrementalRenderer` + `SegmentSpec` + `SegmentProgress` (`tools/lib/incremental.py`) for hash-cached segments and per-core `[Core k/N]` progress.
- **Reuse to save tokens**: Import from `tools/lib/` and `tools/` instead of duplicating boilerplate; extract recurring helpers into `tools/lib/`.
- **Portable & resolution-scaled**: Resolve paths via `lib.project_path(...)`, fonts via `lib.fonts`, and author coordinates in `1080p` virtual space scaled by `profile.scale` (`--draft` / `1080p` / `4K`).
- **4K ROI discipline**: A `3840×2160` `float32` frame is ~100 MB. Apply glows, ripples, and subtitles in-place on tight ROI boxes (`blit_sprite_uint8`, `add_radial_glow_roi`) — never allocate full-frame `float32` buffers per frame. Put FFmpeg `-ss` before `-i`.
- **Optical typography centering**: Avoid unnecessary trailing punctuation on centered titles/cards; when full-width CJK punctuation is present, center by tight non-transparent alpha bbox rather than nominal font advance.
- **Music-driven pacing**: Match cut rhythm, framing, and light intensity to BGM energy progression (`compute_audio_rms` / beat grid) rather than uniform flat pacing.

## Boundaries

- **Always**:
  - Render `--draft` first and let a human review **reading speed & animation pacing** (~4–5 CJK chars/sec hold time) before full-resolution renders.
  - Re-verify **beat/audio sync** (duration & anchor error <= 1 frame) after any edit to clip durations, transitions, or audio slices.
  - Validate multi-core `-c:v copy` concat outputs for consistent resolution/fps/duration and zero seam flashes, plus human framing (`inspect_video.py --grid` — never cut half a face or across the neck/chin).
  - Run `.venv/bin/python tests/test_smoke.py` after modifying `tools/`.
- **Ask First**:
  - Before starting multi-scene edits: align with the user on BGM tone and emotional arc.
  - Before adding dependencies to `pyproject.toml`, trading visual quality for speed, or using footage that cannot avoid face cropping.
- **Never**:
  - Commit media, binaries, fonts, or `.cache_*/` directories.
  - Manage versions by copying `*_v1.py` / `*_v2.py` files (use Git commits/tags).
  - Hardcode OS-specific font paths or CWD-relative asset paths.
