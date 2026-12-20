# xingyun-video-toolkit（星雲小工坊 Video-as-Code 视频渲染工具库）

一套基于 Python + OpenCV + Pillow + FFmpeg 的 **Video-as-Code（代码即视频工程）** 开源工具库与渲染基础引擎，由星雲小工坊在实际视频制作项目中持续沉淀与迭代。

## 🎬 按视频期数找同款特效（Showcases）

如果你在星雲小工坊发布的某期视频中看到了喜欢的片尾、转场、预告片或字幕动效，可直接按期进入对应目录查看效果清单并获取脱敏可复现脚本（总览见 [`showcases/README.md`](showcases/README.md)）：

| 发布日期 | 视频企划 | 特效导览与脚本目录 | 本期特色效果 |
| :---: | :--- | :--- | :--- |
| **2026-12-22** | **2026 生日祝福特别企划** | [`showcases/2026-12-22-birthday-special/`](showcases/2026-12-22-birthday-special/README.md) | 全部 5 款特效已开源并配齐实景预览动图：星海五段式片尾报幕、复古老放映机/胶片转场、暖调烛火化星尘与磨砂语音气泡转场、30s 影院级悬念预告片框架、影视级场景化歌词字幕动效 |

### ✨ 实景动图预览画廊（点击脚本名直达源码与一键复现）

| 效果动图预览 | 特效模块与说明 |
| :---: | :--- |
| ![星海五段式片尾报幕](showcases/2026-12-22-birthday-special/previews/end_credits_starlight.gif) | **[星海五段式片尾报幕](showcases/2026-12-22-birthday-special/end_credits_starlight.py)**<br>献词渐显 + 宽平顶高亮慢速滚动名单 + 发光艺术字星海旋聚 + 压轴寄语 + 厂牌徽章落版 |
| ![老放映机与胶片闪回转场](showcases/2026-12-22-birthday-special/previews/film_projector_transition.gif) | **[老放映机 & 胶片闪回转场](tools/make_projector_flashback.py)**<br>16mm/35mm 胶片齿孔滚动、漏光闪烁、加速照片闪回与复古机械音效 |
| ![暖调烛火化星尘与磨砂语音气泡转场](showcases/2026-12-22-birthday-special/previews/candle_starlight_transition.gif) | **[暖调烛火化星尘 & 磨砂语音气泡转场](showcases/2026-12-22-birthday-special/candle_starlight_transition.py)**<br>暖金烛火吹散化星尘 + 动态声波磨砂玻璃语音气泡 + 汇流「▶ 正在播放」 |
| ![30s 影院级悬念预告片框架](showcases/2026-12-22-birthday-special/previews/cinematic_trailer_framework.gif) | **[30s 影院级悬念预告片框架](showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py)**<br>2.39:1 宽银幕遮幅 + 70 BPM 节拍硬切 + 三联屏 + 变形炫光 + 骤停 Drop 揭晓大卡 |
| ![影视级场景化歌词字幕动效](showcases/2026-12-22-birthday-special/previews/cinematic_lyrics_subtitles.gif) | **[影视级场景化歌词字幕动效](showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py)**<br>多情绪主题配色 + 音频能量脉冲 + 流光扫光 + 诗意右侧竖排/横排双排版 |

## 核心能力

- **分段增量多核渲染引擎（`tools/lib/incremental.py`）**
  - 按时间线分段计算 SHA256 参数与素材指纹，自动缓存至 `.cache_<name>/`，二次精修仅重渲变更段落；
  - 支持多进程并行渲染与 `--draft` 极速审片模式，最后通过 FFmpeg `-c:v copy` 无损零重编码拼接混音；
  - **全环境每核实时进度看板**：TTY 终端下 ANSI 多行原位刷新，非 TTY（日志/后台/CI/Agent）下自动输出无转义码定时快照，实时展示总进度条及每一核 `[Core k/N]` 的帧数、fps 与剩余时间。
- **跨平台媒体与字体基础设施（`tools/lib/`）**
  - `ffmpeg_utils.py`：内置 FFmpeg（无需全局安装）、Intel QSV 硬件加速探测与 `libx264`/`libx265` 自动回退、rawvideo 管道与混音；
  - `media.py`：零 `ffprobe` 视频元数据探测、FFmpeg 快寻抽帧、立体声读写、径向暗角遮罩；
  - `fonts.py`：跨平台字体目录探测（Windows / WSL / Linux + `tools/fonts/`）、逐字缺字防豆腐块回退、纵向渐变艺术字渲染；
  - `compositing.py` & `cover_wall.py`：常用缓动曲线、外发光 Sprite 合成、透明 Logo 紧致裁切、星尘发光粒子与专辑封面墙动态背景。
- **按期收录的作品特效目录（`showcases/`）**
  - 按视频发布日期与期数组织（如 `showcases/2026-12-22-birthday-special/`），每期附带导览 `README.md` 与该期独有的脱敏参数化脚本，方便观众直达同款效果。
- **开箱即用的通用 CLI 工具（`tools/`）**
  - `init_project.py`：一键初始化标准 Video-as-Code 项目目录骨架与多核增量脚本模板；
  - `inspect_video.py`：输出紧凑 JSON 视频规格 + 生成带时间戳水印的 `cols×rows` 审片拼图（Contact Sheet）；
  - `convert_to_h264.py`：任意视频转通用兼容 H.264 + AAC MP4（带实时秒数进度条）；
  - `md_to_pdf.py`：将含标注截图的 Markdown 审片文档排版导出为 A4 PDF；
  - `make_projector_flashback.py` / `make_projector_transition_preview.py` / `make_film_reel_transition.py`：16mm/35mm 老放映机与老胶片闪回转场工具。

## 快速开始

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

## Authors / Co-Created By

- **鲁智深倒拔二叉树**（星雲小工坊 / `@latentvector-719`）
- **Antigravity**（AI Co-Author）

## License

MIT License
