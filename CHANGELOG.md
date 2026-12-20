# Changelog

本项目采用语义化版本（Semantic Versioning），随星雲小工坊的视频项目实战持续沉淀与发布通用渲染工具。

## [v1.3.0] - 2026-12-20

### Added & Improved
- **字体渲染引擎增强（`tools/lib/fonts.py`）**：
  - 新增 `shear_rgba_italic()` 预乘 Alpha 水平错切函数，支持在无原生斜体字库时通过 `render_text_image(..., italic_deg=...)` / `render_gradient_text(..., italic_deg=...)` 无黑边合成自然斜体；
  - 新增 `FONT_WENKAI`、`FONT_YOZAI`、`FONT_SERIF_LIGHT` 与 `BUNDLED_BRUSH_FALLBACKS` 内置回退链，支持按需传入自定义 `fallbacks`；
  - 修复 `FONT_BOLD` 在纯 Linux 环境下默认回退为斜体字库的问题，改为正体优先（`LXGWWenKai-Regular.ttf` / `NotoSansCJK-Bold`）；
  - 增强 `has_glyph()` 对异常字形 `OSError` 的容错处理。
- **亮背景字幕可读性增强（`tools/lib/compositing.py`）**：
  - `glow_sprite()` 新增可选参数 `shadow_radius` 与 `shadow_strength`，支持在不压暗视频背景的前提下强化白色/渐变字幕的柔和暗底投影。

## [v1.2.0] - 2026-12-20

### Added & Changed
- 新增按视频发布期数组织的 [`showcases/`](showcases/README.md) 作品同款特效导航目录，并在首页 `README.md` 新增「🎬 按视频期数找同款特效」索引表，方便观众按期直达同款脚本。
- 创建首期作品目录 [`showcases/2026-12-22-birthday-special/`](showcases/2026-12-22-birthday-special/README.md)（2026 生日祝福特别企划，预计 2026-12-22 发布），将 `end_credits_starlight.py` 归位至本期目录并附带完整的本期效果导览清单。

## [v1.1.0] - 2026-12-20

### Added
- 新增项目级精品特效模板库 [`templates/`](templates/README.md)。
- 首批上线 [`templates/end_credits_starlight.py`](templates/end_credits_starlight.py) 五段式星海片尾报幕通用模板（支持 `--init-config` / `--config` JSON 配置自定义分组名单与祝福星海、可选封面墙背景与 BGM 自动淡入淡出混音、多核增量与每核实时进度条）。

## [v1.0.1] - 2026-12-20

### Added
- 新增零素材依赖的可运行示例 [`examples/demo_starlight_credits.py`](examples/demo_starlight_credits.py)，开箱演示多核增量渲染、每核实时进度看板、渐变发光艺术字与星尘粒子合成。
- 新增轻量自动化冒烟测试 [`tests/test_smoke.py`](tests/test_smoke.py)，每次发版前自动校验字体回退、FFmpeg 管道、多核增量拼接、视频体检与审片拼图。
- 新增本 `CHANGELOG.md` 版本演进日志。

## [v1.0.0] - 2026-12-20

### Added
- 首次公开星雲小工坊 Video-as-Code 通用工具库与 AI 协同剪辑规范（`AGENTS.md`）。
- 共享基础库 `tools/lib/`：分段增量多核渲染引擎与全环境每核进度看板（`incremental.py`）、FFmpeg 管道与硬件编码自动回退（`ffmpeg_utils.py`）、媒体探测/抽帧/立体声读写/暗角（`media.py`）、跨平台防缺字字体引擎与渐变艺术字（`fonts.py`）、Sprite 发光与星尘合成（`compositing.py`）、专辑封面墙背景（`cover_wall.py`）。
- 通用 CLI 工具集 `tools/`：项目脚手架（`init_project.py`）、视频体检与带时间戳审片拼图（`inspect_video.py`）、带进度条的 H.264 转码（`convert_to_h264.py`）、审片 Markdown 转 A4 PDF（`md_to_pdf.py`）及老放映机/老胶片闪回转场工具。
