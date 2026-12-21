# AGENTS.md — xingyun-video-toolkit 通用协作指南

本文件面向使用本仓库开展 **Video-as-Code（代码即视频工程）** 创作的开发者与 AI 编程助手（Antigravity、Cursor、Claude Code、Codex 等），约定仓库结构、常用命令、渲染开发规范以及构图与性能红线。

## 1. 仓库结构与文件边界

- `tools/lib/`：跨项目复用的共享渲染基础库（分段增量引擎、FFmpeg 管道、媒体探测、跨平台字体、Sprite/光学/ROI 合成、音频 DSP、角标修复、3D 样条轨迹、封面墙）。
- `tools/`：通用 CLI 工具（项目脚手架、视频体检拼图、H.264 转码、SRT 字幕叠加、胶片转场、Markdown 转 PDF）与字体清单 `tools/fonts/FONTS.md`。
- `showcases/`：按作品期数归档的脱敏参数化特效、转场、预告片与封面模板（均附预览图）。
- `examples/` & `tests/`：零外部素材可运行示例与轻量冒烟测试。
- **新建个人/团队视频项目**：使用 `tools/init_project.py` 在独立目录 `<project>/` 下隔离 `scripts/`（渲染脚本）与 `docs/`（分镜/字幕纯文本）；所有原始素材、音频、贴图、成品视频、字体二进制与 `.cache_*/` 缓存均由 `.gitignore` 排除，严禁提交进 Git。

## 2. 环境与常用命令

```bash
# 初始化或重建 Python 3.12 共享环境（自动内置 FFmpeg）
uv sync --python 3.12

# 运行冒烟测试（改动 tools/lib 或 tools/ 后必跑）
.venv/bin/python tests/test_smoke.py

# 初始化一个新视频项目骨架
.venv/bin/python tools/init_project.py <project-slug> --title "<项目名>" --script render_main

# 视频规格体检与审片拼图（Contact Sheet）
.venv/bin/python tools/inspect_video.py <video.mp4> --grid /tmp/sheet.jpg --cols 4 --rows 3
```

## 3. 渲染脚本开发准则

- **分段增量与多核进度条**：渲染脚本默认接入 `tools/lib/incremental.py`（`IncrementalRenderer`、`SegmentSpec`、`SegmentProgress`、`add_incremental_args`），按时间线分段缓存并支持 `--segments` 局部重渲；在 TTY 与非 TTY（日志/后台/CI）环境下均实时输出总进度与每核 `[Core k/N]` 进度。
- **跨平台路径与字体**：文件路径通过 `lib.project_path(...)` 解析，字体通过 `lib.fonts` 自动跨平台探测与逐字回退，确保脚本在任意工作目录及 Linux/WSL/Windows 下均可运行。
- **统一虚拟坐标系与草稿优先**：基于统一参考坐标系（如 `1080p`）编排布局，通过 `profile.scale` 无损缩放至 `--draft`、`1080p` 与 `4K`（含横竖双画幅安全区适配）；始终先以 `--draft` 验证构图与节奏，确认无误后再渲染高规格终版。
- **Git 版本控制**：每次改动脚本及时提交，重要定稿打 `git tag`；需要回溯历史视觉效果时统一通过 Git 检出重渲，不通过复制大量 `*_v1.py` / `*_v2.py` 副本管理版本。

## 4. 构图、运动与 4K 性能红线

- **人物构图红线**：任何缩放、裁剪、分屏（如三联屏）、宽银幕遮幅或转场构图，严禁裁切人物半张脸或从颈部、下巴、额头生硬截断；渲染后优先使用 `tools/inspect_video.py --grid` 抽帧拼图核验。
- **运动连续性与视觉对齐**：跨镜头连续运动元素优先使用连续样条与平滑姿态/速度曲线（参见 `tools/lib/spline_rig.py`），避免分段硬切坐标或低速航向跳变；触发式动效保持「触达 → 视觉/声学反馈 → 动画启动」的因果时序；跟随文本的装饰或光标应基于渲染后实测像素宽度动态计算偏移，不硬编码固定坐标。
- **硬件利用与 4K 内存控制**：
  - 优先启用多进程分段并行与硬件编码自动回退（QSV / VAAPI → `libx264`/`libx265`），解码长视频时将 FFmpeg `-ss` 置于 `-i` 前启用关键帧快寻；
  - 4K 分辨率下单帧 `float32` 画布约占 100 MB，所有局部光晕、涟漪、扫光与字幕叠加必须在紧致 ROI 包围盒内原地合成（如 `blit_sprite_uint8`、`add_radial_glow_roi`），避免每帧分配全帧 `float32` 临时缓冲。
