# Changelog

本项目采用语义化版本（Semantic Versioning），随星雲小工坊的视频项目实战持续沉淀与发布通用渲染工具。

## [v1.8.0] - 2026-12-25

### Added & Improved
- **多层拉普拉斯金字塔无痕融合（`tools/lib/compositing.py`）**：
  - 沉淀自 4K 跨平台正片封面画幅延展管线，新增 `laplacian_pyramid_blend(bg, fg, mask, levels=6)`（Burt-Adelson 多频段融合：低频光影与色温宽域平滑过渡消除硬拼缝，高频纹理保持锐利无重影），并纳入 `tests/test_smoke.py` 自动化校验。
- **跨平台多画幅封面与分集系列海报升级（`showcases/2026-12-22-birthday-special/poster_cover_composer.py`）**：
  - 在原有 `16:9`（`1920×1080`）基础上新增原生 `4:3`（`2880×2160`，兼容 B站 `16:10` 裁切安全带并避让右下时长角标）与 `3:4`（`2160×2880`，避让抖音左上置顶/左下播放量与小红书右上角标）两套 4K 布局；
  - 新增 `--chapter-num` / `--chapter-title` 移动端缩略图高可读分集系列模式（`01 | 章节标题` 鎏金编号 + 斜杠分隔 + 深色描边防缩略发糊），接入 `laplacian_pyramid_blend` 实现斜射追光与体积云层底图无痕融合，并更新双画幅拼图预览 `previews/poster_cover_composer.jpg`。

## [v1.7.1] - 2026-12-21

### Improved
- **通用 H.264 转码工具增强（`tools/convert_to_h264.py`）**：
  - 新增分辨率缩放（`--scale` / `--width` / `--height`）、帧率重采样（`--fps`）、VBV 峰值码率控制（`--maxrate` / `--bufsize`）与本地暂存写入，提升跨平台高规格母带转码稳定性；同步更新 `TOOLS.md` 命令速查。

## [v1.7.0] - 2026-12-21

### Added & Improved
- **全连续 $C^2$ 样条轨迹与真 3D 双翼引导物引擎（`tools/lib/spline_rig.py`）**：
  - 沉淀自 4K60fps 线上工坊交互导览宣传片，新增 `ContinuousSplineTrack`（240Hz 时间加权三次 Hermite 样条、`stop=True` 驻点蓄力非线性加速离场、宏观飞行与局部 `HoverOscillation` 悬停微浮解耦、$S^1$ 测地展开角速度限幅与零相位高斯滤波、连续积分拍翅相位）与 `ButterflyWingRig`（矢量预烘焙双翼、亚像素偶数包围盒真 3D 铰链透视投影、固定背视层序消除 Z-fighting、恒定世界出生时间戳星尘尾迹），以及 4K 零全帧拷贝的 `add_radial_glow_roi` 与 `draw_touch_ripple_roi`。
- **2.5D 虚拟镜头视差运镜、3D 翻牌与微交互音效扩展（`tools/lib/compositing.py` & `tools/lib/audio_dsp.py`）**：
  - `compositing.py` 新增 `cam_focus`（大特写切入 → 零跳变平滑拉远归中）、`cam_project`、`cam_blit`、`apply_camera_bg`、`warp_sprite_3d_y`（预乘 Alpha 绕 Y 轴 3D 透视翻牌与余弦明暗）、`rotate_sprite_rgba` 与 `apply_diagonal_sheen_roi`；
  - `audio_dsp.py` 新增 `synth_celesta_bell`（钢片琴/琉璃触碰泛音）、`synth_card_flip_swish`（纸牌翻转空气擦掠拟音）与 `synth_corridor_flythrough`（空间长廊和弦垫音与立体声多普勒气流），全部纳入 `tests/test_smoke.py` 自动化校验。
- **新增交互导览宣传片期数目录与 3 套横竖同源脱敏模板（[`showcases/2026-12-21-interactive-atelier-promo/`](showcases/2026-12-21-interactive-atelier-promo/README.md)）**：
  - `butterfly_guided_ui_showcase.py`：3D 飞蝶导览、`Touch → Ripple → +0.18s Animation` 因果涟漪翻卡与票根滑入、点触起转黑胶唱盘及古铜金 Alpha 混合高对比同心声波圆环（附 `previews/butterfly_guided_ui_showcase.gif`）；
  - `dual_aspect_voyage_stack.py`：单一连续浮动镜头下的叠牌海报滑入与 GPS 坐标卡全连续交叉叠化，单时间线自适应 `16:9` 与 `9:16`（附 `previews/dual_aspect_voyage_stack.gif`）；
  - `ripple_cascade_to_3d_corridor.py`：沿时间轴纵列依次点出涟漪逐一唤出创作者名牌 + 零点击飞行途中 2D 名牌原位内倾 `64°` 升维为 3D 走廊立牌并同轴衔接星海画碑与星盘拱门 + 实测文本宽度贴合搜索框光标落版（附 `previews/ripple_cascade_to_3d_corridor.gif`）。
- **AI 协同与动态视觉规范升级（`AGENTS.md`）**：
  - 新增第 7 节「交互叙事编排、运动连续性与横竖同源 4K 协同规范」，系统沉淀因果交互时序、$S^1$ 测地姿态防闪动、零点击 2D→3D 升维、动态测宽对齐及 4K 局部 ROI 内存带宽准则。

## [v1.6.0] - 2026-12-21

### Added & Improved
- **通用角标与亮笔触修复库（`tools/lib/inpaint.py`）**：
  - 沉淀自终版预告片与封面管线，新增 `WatermarkCleaner`（多帧暗场采样逆向 Alpha 合成还原 + 边缘膨胀 Telea 修复）与 `inpaint_bright_strokes`（局部中值差分亮笔触掩膜提取与 Telea 修复），并重构 `poster_cover_composer.py` 直接复用。
- **光学镜头与 4K 高速合成原语（`tools/lib/compositing.py`）**：
  - 新增 `blit_sprite_uint8`（零全帧 `float32` 拷贝的原地 ROI 合成，面向 4K60fps 源视频叠加）、`blur_sprite`（预乘 Alpha 光学拉焦 Rack Focus）、`chromatic_aberration`（水平 RGB 通道色差）、`camera_shake`（亚像素镜头微震）与 `draw_four_point_star`（四角星芒几何生成），全部纳入 `tests/test_smoke.py` 校验。
- **4K60fps 源视频 SRT 字幕高速叠加工具（`tools/render_srt_subtitles.py`）**：
  - 沉淀自正片 4K60fps 字幕管线，支持 FFmpeg `-ss` 快寻管道解码、原地 `uint8` ROI 合成、预乘 Alpha 水平斜体错切、右侧传统竖排中英数字混排与 `--passthrough` 纯透传防叠字区间，附循环预览动图 `previews/srt_video_subtitles.gif`。
- **长期公开规范补充（`AGENTS.md`）**：
  - 明确仅沉淀最终发布视频实际采用的能力，未采纳的备选草稿不进入公开仓库。

## [v1.5.0] - 2026-12-21

### Added & Improved
- **通用音频 DSP 与预告片音效合成库（`tools/lib/audio_dsp.py`）**：
  - 沉淀自单曲先导预告与全片预告片的音频管线，新增纯 NumPy 实现的二阶串联时变低通滤波器（`time_varying_lowpass`，支持频谱扫频过渡）、FFT 脉冲响应卷积混响尾音（`convolve_hall_reverb`）、低频音高下潜脉冲（`synth_sub_pulse`）、连续上扫渐强音（`synth_riser`）与立体声峰值归一化限幅（`normalize_peak`），并纳入 `tests/test_smoke.py` 自动化校验。
- **新增 2 套预告片与封面排版模板（[`showcases/2026-12-22-birthday-special/`](showcases/2026-12-22-birthday-special/README.md)）**：
  - 新增 `single_teaser_music_film.py`：16:9 全画幅单曲先导预告合成模板，涵盖超椭圆柔边暗角、细线星芒画框、漂浮散景光斑、光晕叠化（Light-Bloom Cross-Dissolve）、下三分之一安全区歌词擦除扫光、时变低通滤波入歌与卷积混响黑场留白（Blackout Pause），附循环预览动图 `previews/single_teaser_music_film.gif`；
  - 新增 `poster_cover_composer.py`：16:9 预告片封面与海报排版合成工具，涵盖黑场重置与 S 曲线对比度校正、定向高斯压暗遮罩（Readability Scrim）、可选角落中值差分 Telea 修复、竖排纵向渐变主标题、像素级基线对齐排期、2×2 对齐平台网格及径向暗底透明 Logo 叠加，附预览图 `previews/poster_cover_composer.jpg`。
- **2.39:1 宽银幕预告片框架增强（`cinematic_trailer_framework.py`）**：
  - 接入 `lib.audio_dsp` 实现开场时变低通滤波渐开、上扫渐强音（Riser Sweep）与 Drop 低频下潜脉冲，统一文档表述为标准影视与技术术语。
- **按单支视频拆分索引与长期文档/预览规范沉淀**：
  - 在 `README.md`、`showcases/README.md` 与 `showcases/2026-12-22-birthday-special/README.md` 中将本期企划拆分为 3 支独立视频条目（`2026-12-18` 应援单曲先导预告片、`2026-12-20` 全片先导预告片、`2026-12-22` 生日特别企划正片）；
  - 在 `AGENTS.md` 新增第 6 条长期规范，明确公开沉淀必须同步文档、配齐 `.gif`/`.jpg` 预览并使用克制的影视与技术术语。

## [v1.4.0] - 2026-12-20

### Added & Improved
- **首期作品 5 套合成与转场模板全部脱敏上线并配齐 GIF 预览（[`showcases/2026-12-22-birthday-special/`](showcases/2026-12-22-birthday-special/README.md)）**：
  - 新增 `candle_starlight_transition.py`（暖光粒子消散转场 + 半透明磨砂玻璃气泡与动态频谱波形条 + 向心缩放汇聚过渡）；
  - 新增 `cinematic_trailer_framework.py`（2.39:1 Letterbox 遮幅 + 70 BPM 节拍硬切 + Triptych 三分屏 + Anamorphic 水平眩光 + 骤停定版字卡）；
  - 新增 `cinematic_lyrics_subtitles.py`（多配色预设 + 音频能量辉光 + 线性扫光遮罩 + 横排/竖排双版式字幕引擎）；
  - 为全部 5 套模块生成并内嵌循环预览动图（`previews/*.gif`），直接展示于仓库首页 `README.md`。
- **共享合成库增强（`tools/lib/compositing.py`）**：
  - `blit_sprite()` 与 `add_glow_points()` 新增可选 `scale` 参数，原生支持 1080p 虚拟坐标系向 `--draft` / 1080p / 4K 任意分辨率透明缩放。
- **文档与字体清单同步**：更新 `TOOLS.md` 与 `tools/fonts/FONTS.md` 速查条目，修正历史链接。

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
- 新增项目级精品特效模板库（现已归位至 [`showcases/`](showcases/README.md)）。
- 首批上线 [`end_credits_starlight.py`](showcases/2026-12-22-birthday-special/end_credits_starlight.py) 五段式星海片尾报幕通用模板（支持 `--init-config` / `--config` JSON 配置自定义分组名单与祝福星海、可选封面墙背景与 BGM 自动淡入淡出混音、多核增量与每核实时进度条）。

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
