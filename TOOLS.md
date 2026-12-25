# 星雲小工坊 — 通用工具与共享库速查（TOOLS）

> **定位**：高密度 API 与 CLI 速查表（仅记录跨项目通用的 `tools/` 与 `tools/lib/`；单次项目专用脚本记录在 `<project>/PROJECT.md`）。

## 1. 共享运行环境

- **环境**：`.venv/bin/python`（Python `3.12.16`，`uv sync --python 3.12` 重建，配置见 `pyproject.toml` / `uv.lock`）
- **核心依赖**：`imageio-ffmpeg 0.8.2`（内置 FFmpeg `9.0.2`）、`opencv-python-headless 5.1.0.95`、`numpy 2.5.5`、`pillow 13.0.0`
- **共享字体**：`tools/fonts/` 17 款开源中文字体（清单见 [tools/fonts/FONTS.md](tools/fonts/FONTS.md)），跨平台自动映射

## 2. 共享基础库（`tools/lib/`）

在任意 `<project>/scripts/*.py` 中，将仓库 `tools/` 加入 `sys.path` 后直接 `from lib import ...`：

| 模块 | 核心导出 | 一句话用途 |
| :--- | :--- | :--- |
| `lib/__init__.py` | `PROJECT_ROOT`, `project_path(*parts)` | 跨目录绝对根路径解析（任意 CWD 可运行） |
| `lib/incremental.py` | `IncrementalRenderer`, `SegmentSpec`, `SegmentProgress`, `add_incremental_args`, `build_render_profile`, `parse_segments_arg`, `file_fingerprint` | 分段增量缓存 + 多核并行 + **全环境（TTY/非 TTY）每核 `[Core k/N]` 实时进度看板** |
| `lib/ffmpeg_utils.py` | `get_ffmpeg`, `detect_hw_encoder`, `resolve_encoder`, `open_video_writer`, `close_video_writer`, `load_audio_mono`, `compute_audio_rms`, `concat_and_mux` | 内置 FFmpeg、QSV→`libx264`/`libx265` 自动回退、rawvideo 管道与 `-c:v copy` 无损拼接混音 |
| `lib/media.py` | `VideoInfo`, `probe_video`, `probe_duration`, `extract_frames`, `load_audio_stereo`, `write_wav_stereo`, `make_vignette` | 媒体元信息探测、FFmpeg 快速抽帧、立体声读写、径向暗角遮罩 |
| `lib/fonts.py` | `FONT_REG/BOLD/THIN/FLOW/KAI/BRUSH/WENKAI/YOZAI/SERIF_LIGHT/SYM`, `BUNDLED_BRUSH_FALLBACKS`, `pick_font`, `pick_system_font`, `get_font`, `has_glyph`, `font_for_char`, `shear_rgba_italic`, `render_text_image`, `render_gradient_text` | 跨平台字体探测、仓库内置零缺字回退链、无痕预乘 Alpha 斜切（`italic_deg`）与渐变艺术字渲染 |
| `lib/compositing.py` | `Sprite`, `smoothstep`, `ease_out`, `ease_in_out`, `seg_progress`, `to_sprite`, `glow_sprite`, `scale_sprite`, `blit_sprite`, `blit_sprite_uint8`, `blur_sprite`, `chromatic_aberration`, `camera_shake`, `draw_four_point_star`, `tight_crop_rgba`, `load_logo_sprite`, `add_glow_points`, `cam_focus`, `cam_project`, `cam_blit`, `apply_camera_bg`, `warp_sprite_3d_y`, `rotate_sprite_rgba`, `apply_diagonal_sheen_roi`, `laplacian_pyramid_blend` | 缓动曲线、发光投影 Sprite、2.5D 视差对焦运镜、预乘 Alpha 3D 翻牌/旋转、局部 ROI 烫金扫光、光学拉焦、原地 `uint8` 合成与多层拉普拉斯金字塔无痕融合 |
| `lib/spline_rig.py` | `SplineKeyframe`, `HoverOscillation`, `TrajectorySample`, `ContinuousSplineTrack`, `ButterflyWingRig`, `add_radial_glow_roi`, `draw_touch_ripple_roi` | 240Hz 三次 Hermite 样条 + S¹ 测地角速度限幅姿态解算、真 3D 铰链双翼飞蝶与恒定出生时刻星尘尾迹、局部 ROI 光晕与双环触碰涟漪 |
| `lib/audio_dsp.py` | `time_varying_lowpass`, `convolve_hall_reverb`, `synth_sub_pulse`, `synth_riser`, `synth_celesta_bell`, `synth_card_flip_swish`, `synth_corridor_flythrough`, `normalize_peak` | 二阶串联时变低通滤波、脉冲响应卷积混响、低频脉冲/上扫渐强、钢片琴触碰泛音、纸牌翻转擦掠与 3D 走廊多普勒穿梭音效合成 |
| `lib/inpaint.py` | `WatermarkCleaner`, `inpaint_bright_strokes` | 多帧暗场模板逆向合成去角标、局部中值差分亮笔触检测与 Telea 修复 |
| `lib/cover_wall.py` | `CoverWallBackground`, `list_cover_images`, `covers_dir_fingerprint` | 专辑封面墙动态背景渲染 |

## 3. 全局通用 CLI 工具（`tools/`）

```bash
# 1. 新建项目骨架 + 可选生成标准多核增量脚本模板
.venv/bin/python tools/init_project.py <slug> --title "<项目名>" [--script render_main]

# 2. 视频体检（紧凑 JSON 规格）+ 生成带时间戳的 4x3 审片拼图（看 1 张图审全片）
.venv/bin/python tools/inspect_video.py <video.mp4> [--grid /tmp/sheet.jpg --cols 4 --rows 3] [--times 1.5,12,28]

# 3. 任意视频转通用 H.264 + AAC / 降分辨率降帧率瘦身压制（默认无损拷音轨，带实时秒数进度条）
.venv/bin/python tools/convert_to_h264.py <input.mp4> [-o out.mp4] [--crf 18] [--preset medium] [--height 1080] [--fps 30] [--maxrate 3200]

# 4. 审片 Markdown 文档（含标注截图）转 A4 PDF
.venv/bin/python tools/md_to_pdf.py <input.md> <output.pdf>

# 5. 通用复古转场：老放映机独立过场 / 两段衔接预览 / 老胶片照片闪回
.venv/bin/python tools/make_projector_flashback.py -o <out.mp4>
.venv/bin/python tools/make_projector_transition_preview.py --v1 <a.mp4> --v2 <b.mp4> -o <out.mp4>
.venv/bin/python tools/make_film_reel_transition.py --v1 <a.mp4> --v2 <b.mp4> --photos <dir> -o <out.mp4>

# 6. 4K60fps 源视频 SRT 字幕高速叠加（支持斜体错切、右侧竖排与透传不叠字区间）
.venv/bin/python tools/render_srt_subtitles.py --video <in.mp4> --srt <subs.srt> --italic-deg 11 --passthrough "12.0-18.5" -o <out.mp4>
.venv/bin/python tools/render_srt_subtitles.py --demo --draft --workers 3 -o /tmp/srt_demo.mp4
```
