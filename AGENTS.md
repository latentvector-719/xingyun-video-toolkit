# AGENTS.md

Concise Video-as-Code & NLE operating rules for AI coding agents using **xingyun-video-toolkit** (Python 3.12).

## Environment & Commands

- **Runtime**: `.venv/bin/python` (Python 3.12 via `uv`, bundles FFmpeg via `imageio-ffmpeg`).
- **Setup**: `uv sync --python 3.12`
- **Smoke test** (after editing `tools/`): `.venv/bin/python tests/test_smoke.py`
- **New project**: `.venv/bin/python tools/init_project.py <slug> --title "<Title>" --script render_main`
- **Draft render**: `.venv/bin/python <project>/scripts/render_main.py --draft`
- **Contact-sheet QC**: `.venv/bin/python tools/inspect_video.py <video.mp4> --grid /tmp/sheet.jpg --cols 4 --rows 3`

## Repository Map

- `tools/lib/` — Shared engine (`incremental`, `ffmpeg_utils`, `media`, `fonts`, `compositing`, `audio_dsp`, `inpaint`, `spline_rig`, `cover_wall`). API index: `TOOLS.md`.
- `tools/` — Reusable CLIs (`init_project`, `inspect_video`, `convert_to_h264`, `render_srt_subtitles`, film transitions, `md_to_pdf`).
- `showcases/` — Parameterized zero-asset templates (`--init-config` / `--config` / `--draft`).
- `<project>/` — Per-video workspace (`scripts/` & text `docs/` tracked; `raw/`, `assets/`, `output/` gitignored).

## Editing & Engineering Conventions

- **Absolute timing & roll edits**: Anchor cues to absolute timecodes or beat markers (never cumulative `duration` sums). Absorb local trims inside `[anchor_i, anchor_{i+1}]` so downstream cues never drift.
- **Musical phrasing & transient sync**: Align motion cycles to 4/8-beat bars (resolve 3-vs-4 mismatches with a tail hold or `1+1+2` split). Pre-roll eased entrances so the **apex frame** hits the audio transient; pace cuts and grading to `compute_audio_rms`.
- **Typography & safe zones**: Omit trailing punctuation on centered slates; center CJK text with full-width punctuation by tight **alpha bbox** (not font advance). Keep text within title/lower-third safe zones (>= 5% margin).
- **Incremental & hardware-aware**: Default to `IncrementalRenderer` + `SegmentSpec` + `SegmentProgress`. Probe CPU/RAM and `resolve_encoder` before `1080p`/`4K` renders (skip for `--draft`).
- **1080p virtual space & 4K ROI**: Use `lib.project_path`, `lib.fonts`, and `1080p` coords scaled by `profile.scale`. At `4K`, composite FX/subtitles in-place on tight ROI boxes (`blit_sprite_uint8`, `add_radial_glow_roi`) — no full-frame `float32` buffers; put FFmpeg `-ss` before `-i`.
- **Reuse first**: Import from `tools/lib/` and `tools/` instead of duplicating boilerplate.

## Boundaries

- **Always**:
  - Render `--draft` first for human QC on **reading hold time** (~4–5 CJK chars/sec) and motion pacing before full renders.
  - Re-verify **A/V transient sync** (anchor error <= 1 frame) after any trim, transition, or audio-slice edit, and validate `-c:v copy` segment concats for matching specs and zero seam flashes.
  - Run **Contact-Sheet Framing QC** (`inspect_video.py --grid`): forbid half-face or neck/chin/forehead crops; inspect `/tmp/sheet.jpg` directly if multimodal, else pause for user review.
  - Run `.venv/bin/python tests/test_smoke.py` after modifying `tools/`.
- **Ask First**:
  - Before multi-scene edits: align on BGM emotional arc/tone if unspecified.
  - Before adding `pyproject.toml` dependencies, trading quality for speed, or using footage with unavoidable face crops.
- **Never**:
  - Commit media, binaries, fonts, or `.cache_*/` directories.
  - Manage versions via `*_v1.py` / `*_v2.py` copies (use Git commits/tags).
  - Hardcode OS-specific font paths or CWD-relative asset paths.
