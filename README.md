<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.png">
    <img alt="星雲小工坊 Logo" src="assets/logo-light.png" width="190">
  </picture>

  <h1>xingyun-video-toolkit</h1>

  <p>
    <b>星雲小工坊 · Video-as-Code 视频渲染工具库</b><br/>
    <img src="assets/slogan.svg" alt="飞黄如星，潇洒凌雲 · 星辰大海，为雲而来 · 玫瑰星云，永不凋零" width="780">
  </p>

  <p>
    <img src="https://img.shields.io/badge/Python_3.12+-306998?style=flat&logo=python&logoColor=white" alt="Python 3.12+">&nbsp;
    <img src="https://img.shields.io/badge/OpenCV-5C3EE8?style=flat&logo=opencv&logoColor=white" alt="OpenCV">&nbsp;
    <img src="https://img.shields.io/badge/FFmpeg-007808?style=flat&logo=ffmpeg&logoColor=white" alt="FFmpeg">&nbsp;
    <img src="https://img.shields.io/badge/4K_60fps_Multi--Core-A855F7?style=flat" alt="4K 60fps Multi-Core">&nbsp;
    <img src="https://img.shields.io/badge/MIT_License-10B981?style=flat" alt="MIT License"><br/>
    <a href="https://space.bilibili.com/1603555706" target="_blank"><img src="https://img.shields.io/badge/Bilibili-FB7299?style=flat&logo=bilibili&logoColor=white" alt="Bilibili"></a>&nbsp;
    <a href="https://www.douyin.com/user/MS4wLjABAAAAJcEZAYp1I9ogft-Ti4qykwelTgMzmvbPS-6Sw6oyO_2ZnuBQAzRAXzrZqkdCXSOd" target="_blank"><img src="https://img.shields.io/badge/%E6%8A%96%E9%9F%B3-1F2937?style=flat&logo=tiktok&logoColor=white" alt="抖音"></a>&nbsp;
    <a href="https://weibo.com/u/8419112297" target="_blank"><img src="https://img.shields.io/badge/%E5%BE%AE%E5%8D%9A-E6162D?style=flat&logo=sinaweibo&logoColor=white" alt="微博"></a>&nbsp;
    <a href="https://xhslink.com/o/1kxoj9VwRG8" target="_blank"><img src="https://img.shields.io/badge/%E5%B0%8F%E7%BA%A2%E4%B9%A6-FF2442?style=flat&logo=xiaohongshu&logoColor=white" alt="小红书"></a>
  </p>

  <img src="assets/divider.svg" alt="" width="100%">
</div>

一套基于 Python + OpenCV + Pillow + FFmpeg 的 **Video-as-Code（代码即视频工程）** 开源工具库与渲染基础引擎，沉淀自 **星雲小工坊** 的实际视频制作项目。

## ✨ 关于星雲小工坊

**星雲小工坊**（全平台同名）是由歌手 **黄霄雲** 的粉丝（**魔星**）自发组成的**非官方**粉丝创作团队。

我们以线上“小工坊”的方式用爱发电，围绕黄霄雲的音乐作品、舞台现场与重要纪念节点，持续进行视频剪辑、视觉包装与特效创作。在一次次打磨成片的过程中，我们将复用度高的多核渲染引擎、转场动效与脱敏特效模板开源于此，希望能让更多同好与创作者用代码复现光影。

> *声明：星雲小工坊及本仓库均为粉丝自发维护的非官方非商用项目，不代表艺人及官方立场。*

## 🎬 按视频期数找同款特效（Showcases）

如果你在星雲小工坊发布的某期视频中看到了喜欢的片尾、转场、预告片或字幕动效，可直接按期进入对应目录查看效果清单并获取脱敏可复现脚本（总览见 [`showcases/README.md`](showcases/README.md)）：

| 发布日期 | 视频作品 | 特效导览与脚本入口 | 收录模块 |
| :---: | :--- | :--- | :--- |
| **2026-12-22** | **2026 生日特别企划 · 正片** | [`showcases/2026-12-22-birthday-special/`](showcases/2026-12-22-birthday-special/README.md#三2026-生日特别企划正片2026-12-22) | 滚屏片尾与粒子汇聚、16mm/35mm 胶片过场与放映机闪回、粒子消散与磨砂气泡过场、动态歌词字幕与竖排扫光、4K60fps 源视频 SRT 字幕叠加、`4:3`/`3:4` 跨平台 4K 封面与分集系列排版 |
| **2026-12-21** | **线上创意工坊交互导览宣传片（横竖双版 4K60fps）** | [`showcases/2026-12-21-interactive-atelier-promo/`](showcases/2026-12-21-interactive-atelier-promo/README.md) | 真 3D 飞蝶导览与因果涟漪 UI 交互（含点触起转黑胶与古铜金同心圆）、一镜连贯叠牌画廊横竖同源运镜、时间轴纵列涟漪唤醒与零点击飞行中 `2D → 3D` 星海长廊穿梭 |
| **2026-12-20** | **2026 生日特别企划 · 全片先导预告片** | [`showcases/2026-12-22-birthday-special/`](showcases/2026-12-22-birthday-special/README.md#二全片先导预告片2026-12-20) | 2.39:1 宽银幕节拍硬切与三联屏、16:9 预告片封面排版合成 |
| **2026-12-18** | **2026 生日特别企划 · 应援单曲先导预告片** | [`showcases/2026-12-22-birthday-special/`](showcases/2026-12-22-birthday-special/README.md#一应援单曲先导预告片2026-12-18) | 16:9 全画幅单曲先导预告（光晕叠化 + 时变低通滤波 + 卷积混响留白）、16:9 预告片封面排版合成 |

### 效果预览与脚本索引

| 效果预览 | 模块名称与技术说明 |
| :---: | :--- |
| ![真 3D 飞蝶导览与因果涟漪 UI 交互合成模板](showcases/2026-12-21-interactive-atelier-promo/previews/butterfly_guided_ui_showcase.gif) | **[真 3D 飞蝶导览与因果涟漪 UI 交互合成模板](showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py)**<br>240Hz 三次 Hermite 样条 + S¹ 测地姿态滤波真 3D 双翼飞蝶 + `Touch → Ripple → +0.18s Animation` 因果涟漪翻卡与票根滑入 + 点触起转黑胶唱盘与古铜金 Alpha 同心声波圆环（支持 `16:9` & `9:16`） |
| ![时间轴纵列涟漪唤醒与零点击飞行中 2D->3D 星海长廊穿梭模板](showcases/2026-12-21-interactive-atelier-promo/previews/ripple_cascade_to_3d_corridor.gif) | **[时间轴纵列涟漪唤醒与零点击飞行中 2D→3D 星海长廊穿梭模板](showcases/2026-12-21-interactive-atelier-promo/ripple_cascade_to_3d_corridor.py)**<br>沿时间轴纵列依次点出上行泛音涟漪逐一唤出名牌 + 零点击飞行途中 2D 名牌原位内倾 `64°` 升维为 3D 走廊立牌（含镜面倒影）+ 同轴衔接悬浮艺术画碑与星盘拱门 + 实测字宽贴合光标落版 |
| ![一镜连贯叠牌画廊与横竖同源视差运镜模板](showcases/2026-12-21-interactive-atelier-promo/previews/dual_aspect_voyage_stack.gif) | **[一镜连贯叠牌画廊与横竖同源视差运镜模板](showcases/2026-12-21-interactive-atelier-promo/dual_aspect_voyage_stack.py)**<br>单一连续浮动镜头（消除每屏重置缩放顿挫）+ 飞蝶点触触发叠牌滑入与 GPS 坐标信息卡全连续交叉叠化（`16:9` 双栏 / `9:16` 居中安全区同源） |
| ![五段式滚屏片尾与粒子汇聚](showcases/2026-12-22-birthday-special/previews/end_credits_starlight.gif) | **[五段式滚屏片尾与粒子汇聚](showcases/2026-12-22-birthday-special/end_credits_starlight.py)**<br>开场渐显 + 中心焦段高亮滚屏演职员表 + 粒子向心汇聚字效 + 落版 Logo 合成（支持封面墙背景与 BGM 自动淡入淡出） |
| ![16mm/35mm 胶片过场与放映机闪回](showcases/2026-12-22-birthday-special/previews/film_projector_transition.gif) | **[16mm/35mm 胶片过场与放映机闪回](tools/make_projector_flashback.py)**<br>胶片齿孔滚动、门框抖动、漏光闪烁（Light Leak）与逐帧加速闪回叠化，内置机械快门音效合成 |
| ![粒子消散与磨砂玻璃气泡过场](showcases/2026-12-22-birthday-special/previews/candle_starlight_transition.gif) | **[粒子消散与磨砂玻璃气泡过场](showcases/2026-12-22-birthday-special/candle_starlight_transition.py)**<br>暖光粒子消散转场 + 半透明磨砂 UI 气泡（含动态频谱波形条）+ 向心缩放汇聚过渡 |
| ![2.39:1 宽银幕节拍硬切与三联屏模板](showcases/2026-12-22-birthday-special/previews/cinematic_trailer_framework.gif) | **[2.39:1 宽银幕节拍硬切与三联屏模板](showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py)**<br>2.39:1 遮幅（Letterbox）+ 时变低通滤波开场 + 70 BPM 节拍对齐硬切 + 三分屏（Triptych）+ 变形宽银幕水平眩光（Anamorphic Lens Flare）+ 节拍骤停定版字卡 |
| ![16:9 全画幅单曲先导预告合成模板](showcases/2026-12-22-birthday-special/previews/single_teaser_music_film.gif) | **[16:9 全画幅单曲先导预告合成模板](showcases/2026-12-22-birthday-special/single_teaser_music_film.py)**<br>16:9 超椭圆柔边暗角 + 细线星芒画框 + 光晕叠化（Light-Bloom Cross-Dissolve）+ 时变低通滤波扫频入歌 + 下三分之一书法歌词擦除 + 卷积混响黑场留白（Blackout Pause） |
| ![跨平台多画幅封面与分集系列海报排版工具](showcases/2026-12-22-birthday-special/previews/poster_cover_composer.jpg) | **[跨平台多画幅封面与分集系列海报排版工具](showcases/2026-12-22-birthday-special/poster_cover_composer.py)**<br>原生 `16:9` / `4:3`（`16:10` 安全带）/ `3:4`（移动端缩略图 `01 \| 章节名` 巨字系列）4K 排版 + 多层拉普拉斯金字塔无痕融合 + S 曲线校正与定向压暗遮罩 + Telea 角标修复 |
| ![动态歌词字幕与竖排扫光合成](showcases/2026-12-22-birthday-special/previews/cinematic_lyrics_subtitles.gif) | **[动态歌词字幕与竖排扫光合成](showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py)**<br>多配色预设 + 音频能量驱动辉光 + 线性扫光遮罩（Sweep Light）+ 横排 / 竖排双版式字幕渲染 |
| ![4K60fps 源视频 SRT 字幕叠加引擎](showcases/2026-12-22-birthday-special/previews/srt_video_subtitles.gif) | **[4K60fps 源视频 SRT 字幕叠加引擎](tools/render_srt_subtitles.py)**<br>FFmpeg `-ss` 快寻管道 + 原地 `uint8` ROI 合成 + 预乘 Alpha 斜体错切 + 传统右侧竖排混排 + 透传区间（Passthrough Ranges）防叠字 |

## 核心能力

- **分段增量多核渲染引擎（`tools/lib/incremental.py`）**
  - 按时间线分段计算 SHA256 参数与素材指纹，自动缓存至 `.cache_<name>/`，二次精修仅重渲变更段落；
  - 支持多进程并行渲染与 `--draft` 极速审片模式，最后通过 FFmpeg `-c:v copy` 无损零重编码拼接混音；
  - **全环境每核实时进度看板**：TTY 终端下 ANSI 多行原位刷新，非 TTY（日志/后台/CI/Agent）下自动输出无转义码定时快照，实时展示总进度条及每一核 `[Core k/N]` 的帧数、fps 与剩余时间。
- **跨平台媒体与字体基础设施（`tools/lib/`）**
  - `ffmpeg_utils.py`：内置 FFmpeg（无需全局安装）、Intel QSV 硬件加速探测与 `libx264`/`libx265` 自动回退、rawvideo 管道与混音；
  - `media.py`：零 `ffprobe` 视频元数据探测、FFmpeg 快寻抽帧、立体声读写、径向暗角遮罩；
  - `fonts.py`：跨平台字体目录探测（Windows / WSL / Linux + `tools/fonts/`）、逐字缺字防豆腐块回退、纵向渐变艺术字渲染；
  - `compositing.py` & `cover_wall.py`：缓动曲线、外发光与柔和投影 Sprite、2.5D 视差对焦运镜（`cam_focus`/`cam_blit`）、预乘 Alpha 3D 绕 Y 轴翻牌、局部 ROI 斜向扫光、原地 `uint8` ROI 合成、多层拉普拉斯金字塔无痕融合（`laplacian_pyramid_blend`）、光学拉焦、RGB 色差、镜头微震与专辑封面墙动态背景；
  - `spline_rig.py`：240Hz 三次 Hermite 样条轨迹、宏观飞行与局部悬停解耦、$S^1$ 测地角速度限幅姿态滤波、真 3D 铰链双翼引导飞蝶、恒定出生时刻星尘尾迹与局部 ROI 双环触碰涟漪；
  - `audio_dsp.py`：二阶串联时变低通滤波扫频（Filter Sweep）、FFT 脉冲响应卷积混响尾音、低频音高下潜脉冲、上扫渐强音、钢片琴触碰泛音、纸牌翻转擦掠与 3D 走廊多普勒穿梭音效合成；
  - `inpaint.py`：多帧暗场模板逆向合成去角标、局部中值差分亮笔触检测与 Telea 修复。
- **按期收录的作品特效目录（`showcases/`）**
  - 按视频发布日期与期数组织（如 `showcases/2026-12-22-birthday-special/`），每期附带导览 `README.md` 与该期独有的脱敏参数化脚本，方便观众直达同款效果。
- **开箱即用的通用 CLI 工具（`tools/`）**
  - `init_project.py`：一键初始化标准 Video-as-Code 项目目录骨架与多核增量脚本模板；
  - `inspect_video.py`：输出紧凑 JSON 视频规格 + 生成带时间戳水印的 `cols×rows` 审片拼图（Contact Sheet）；
  - `convert_to_h264.py`：任意视频转通用兼容 H.264 + AAC MP4（带实时秒数进度条）；
  - `md_to_pdf.py`：将含标注截图的 Markdown 审片文档排版导出为 A4 PDF；
  - `render_srt_subtitles.py`：4K60fps 源视频 SRT 字幕高速叠加（斜体错切、右侧竖排混排、透传不叠字区间）；
  - `make_projector_flashback.py` / `make_projector_transition_preview.py` / `make_film_reel_transition.py`：16mm/35mm 老放映机与老胶片闪回转场工具。

## 快速开始

> [!TIP]
> **环境建议**：强烈推荐在 **Linux / macOS 或 Windows WSL2** 环境下配合 AI 编程助手运行本工具库，可避免原生 Windows PowerShell 的字符转义、UTF-8 编码与路径兼容问题，显著提升协作效率。

```bash
# 1. 克隆仓库并安装 Python 3.12 共享环境（自动内置 FFmpeg）
git clone https://github.com/latentvector-719/xingyun-video-toolkit.git
cd xingyun-video-toolkit
uv sync --python 3.12

# 2. 零素材依赖直接试跑示例（多核增量 + 每核实时进度条 + 星空渐变艺术字）
.venv/bin/python examples/demo_starlight_credits.py --draft --workers 2

# 3. 运行冒烟测试校验环境
.venv/bin/python tests/test_smoke.py

# 4. 初始化一个新剪辑项目并生成多核增量脚本模板
.venv/bin/python tools/init_project.py my-video-project --title "我的视频项目" --script render_main

# 5. 视频体检与审片拼图
.venv/bin/python tools/inspect_video.py path/to/video.mp4 --grid /tmp/sheet.jpg --cols 4 --rows 3

# 6. 通用 H.264 兼容转码（带实时进度条）
.venv/bin/python tools/convert_to_h264.py path/to/input.mp4
```

详细 API 与参数说明见 [TOOLS.md](TOOLS.md)，版本演进见 [CHANGELOG.md](CHANGELOG.md)，AI 协同剪辑工作流规范见 [AGENTS.md](AGENTS.md)，推荐开源中文字体清单见 [tools/fonts/FONTS.md](tools/fonts/FONTS.md)。

## Author

- **鲁智深倒拔二叉树**（星雲小工坊 / `@latentvector-719`）

## License

MIT License

<div align="center">
  <img src="assets/divider.svg" alt="" width="100%">

  <p><i>“梦想是不会发光的，发光的是，追梦的你！”</i><br/><sub>—— 黄霄雲</sub></p>

  <p><sub>如果这里的工具帮到了你的视频创作，或者你也是同行的追梦魔星，欢迎点亮右上角的 ⭐ Star，一起把光影写进代码里</sub></p>

  <p><sub>Made with ❤️ by <b>星雲小工坊</b></sub></p>
</div>
