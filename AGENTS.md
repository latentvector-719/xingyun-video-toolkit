# AGENTS.md

Instructions for AI coding agents working with **xingyun-video-toolkit** (Python 3.12 Video-as-Code rendering toolkit). Keep changes minimal, reproducible, and verifiable.

## Environment & Commands

- **Runtime**: Python 3.12 managed by `uv` (`.venv/bin/python`, bundles FFmpeg via `imageio-ffmpeg` — no system `ffmpeg` required).
- **Setup**: `uv sync --python 3.12`
- **Smoke test** (run after any change to `tools/` or `tools/lib/`):
  ```bash
  .venv/bin/python tests/test_smoke.py
  ```
- **Scaffold a new video project**:
  ```bash
  .venv/bin/python tools/init_project.py <project-slug> --title "<Title>" --script render_main
  ```
- **Inspect video & verify framing** (contact sheet):
  ```bash
  .venv/bin/python tools/inspect_video.py <video.mp4> --grid /tmp/sheet.jpg --cols 4 --rows 3
  ```

## Repository Map

- `tools/lib/` — Shared rendering engine (`incremental.py`, `ffmpeg_utils.py`, `media.py`, `fonts.py`, `compositing.py`, `audio_dsp.py`, `inpaint.py`, `spline_rig.py`, `cover_wall.py`). Full API index: `TOOLS.md`.
- `tools/` — Reusable CLI utilities (`init_project.py`, `inspect_video.py`, `convert_to_h264.py`, `render_srt_subtitles.py`, film transitions, `md_to_pdf.py`).
- `showcases/` — Parameterized, zero-asset-runnable templates (`--init-config` / `--config` / `--draft`).
- `<project>/` — User-created project folders (`scripts/` and text `docs/` tracked; `raw/`, `assets/`, `output/` gitignored).

## Coding & Rendering Conventions

- **Incremental & multi-core by default**: Wire new render scripts into `tools/lib/incremental.py` (`IncrementalRenderer`, `SegmentSpec`, `SegmentProgress`, `add_incremental_args`) so unchanged segments stay cached and both TTY and non-TTY logs show per-core `[Core k/N]` progress.
- **CWD- & OS-independent**: Resolve paths with `lib.project_path(...)` and fonts with `lib.fonts` fallback helpers; never hardcode `C:\Windows\Fonts` or relative paths assuming repo root CWD.
- **Resolution-independent layout**: Author coordinates in a canonical `1080p` virtual space scaled by `profile.scale` for `--draft`, `1080p`, and `4K`. Always validate pacing and framing in `--draft` before full-resolution renders.
- **4K memory discipline**: A single `3840×2160` `float32` frame is ~100 MB. Apply local glows, ripples, sheens, and subtitle overlays in-place inside tight ROI bounding boxes (e.g. `blit_sprite_uint8`, `add_radial_glow_roi`) rather than allocating full-frame `float32` buffers per frame.
- **FFmpeg performance**: Place `-ss` before `-i` for fast keyframe seeking; use `lib.ffmpeg_utils.resolve_encoder` for hardware-to-software fallback (QSV/VAAPI -> `libx264`/`libx265`).

## Boundaries

- **Always**:
  - Verify human framing with `tools/inspect_video.py --grid` after layout/crop/letterbox/triptych changes — never slice half a face or cut across the neck/chin/forehead.
  - Run `.venv/bin/python tests/test_smoke.py` before finishing changes to `tools/` or `tools/lib/`.
  - Use Git commits/tags for render script revisions.
- **Ask First**:
  - Before adding new third-party dependencies to `pyproject.toml`.
  - When source footage aspect ratio makes avoiding face-cropping impossible (propose swapping footage or alternative framing first).
  - Before making speed optimizations that noticeably reduce output visual quality.
- **Never**:
  - Commit media, binaries, fonts, or render caches (`*.mp4`, `*.wav`, `*.png`/`*.jpg` outside allowlisted assets, `.cache_*/`).
  - Duplicate scripts as `*_v1.py`, `*_v2.py` to manage versions (use Git history instead).
  - Leave single-threaded CPU bottlenecks in multi-segment renders when `IncrementalRenderer(..., workers=...)` applies.
