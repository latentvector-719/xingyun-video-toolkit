# 2026 生日特别企划 — 视觉合成、转场与封面模板索引

> **涵盖视频**：共 3 支独立视频（`2026-12-18` 应援单曲先导预告片 · `2026-12-20` 全片先导预告片 · `2026-12-22` 生日特别企划正片）  
> **出品**：星雲小工坊  
> **说明**：本目录收录本期企划 3 支视频终版实装沉淀的 **8 套参数化合成、转场、字幕与封面排版脚本**（已脱敏）。全部脚本支持无外部素材直接跑通草稿或示例，视频类脚本统一接入分段哈希增量缓存及多核并行渲染。

---

## 按视频作品分组索引

### 一、应援单曲先导预告片（2026-12-18）

| # | 模块名称 | 脚本路径 | 技术说明 |
| :-: | :--- | :--- | :--- |
| 1 | **16:9 全画幅单曲先导预告合成模板** | [`single_teaser_music_film.py`](single_teaser_music_film.py) | 超椭圆柔边暗角 + 细线星芒画框 + 光晕叠化（Light-Bloom Cross-Dissolve）+ 时变低通滤波入歌 + 卷积混响黑场留白（Blackout Pause） |
| 2 | **跨平台多画幅封面与分集海报排版工具** | [`poster_cover_composer.py`](poster_cover_composer.py) | `16:9` / `4:3` / `3:4` 多画幅排版 + 多层拉普拉斯金字塔融合 + S 曲线校正 + 定向压暗遮罩 + 基线对齐排期 + 2×2 平台网格 |

### 二、全片先导预告片（2026-12-20）

| # | 模块名称 | 脚本路径 | 技术说明 |
| :-: | :--- | :--- | :--- |
| 3 | **2.39:1 宽银幕节拍硬切与三联屏模板** | [`cinematic_trailer_framework.py`](cinematic_trailer_framework.py) | 2.39:1 遮幅（Letterbox）+ 时变低通滤波开场 + 70 BPM 节拍硬切 + 三分屏（Triptych）+ 变形宽银幕水平眩光（Anamorphic Flare）+ 骤停定版字卡 |
| 4 | **跨平台多画幅封面与分集海报排版工具** | [`poster_cover_composer.py`](poster_cover_composer.py) | 透明 Logo 径向暗底衬托（Radial Backing）与投影合成，适用于深色舞台/星空背景海报 |

### 三、2026 生日特别企划正片（2026-12-22）

| # | 模块名称 | 脚本路径 | 技术说明 |
| :-: | :--- | :--- | :--- |
| 5 | **五段式滚屏片尾与粒子汇聚** | [`end_credits_starlight.py`](end_credits_starlight.py) | 开场渐显 + 中心焦段高亮滚屏演职员表 + 粒子向心汇聚字效 + 落版 Logo 合成 |
| 6 | **16mm/35mm 胶片过场与放映机闪回** | [`make_projector_flashback.py`](../../tools/make_projector_flashback.py) / [`make_film_reel_transition.py`](../../tools/make_film_reel_transition.py) | 胶片齿孔滚动、门框抖动、漏光闪烁（Light Leak）、加速闪回叠化与机械快门音效 |
| 7 | **粒子消散与磨砂玻璃气泡过场** | [`candle_starlight_transition.py`](candle_starlight_transition.py) | 暖光粒子消散转场 + 半透明磨砂 UI 气泡（含动态频谱波形条）+ 向心缩放汇聚过渡 |
| 8 | **动态歌词字幕与竖排扫光合成** | [`cinematic_lyrics_subtitles.py`](cinematic_lyrics_subtitles.py) | 多配色预设 + 音频能量驱动辉光 + 线性扫光遮罩（Sweep Light）+ 横排 / 竖排双版式字幕 |
| 9 | **4K60fps 源视频 SRT 字幕叠加引擎** | [`render_srt_subtitles.py`](../../tools/render_srt_subtitles.py) | FFmpeg `-ss` 快寻管道 + 原地 `uint8` ROI 合成 + 预乘 Alpha 斜体错切 + 传统右侧竖排混排 + 透传不叠字区间（Passthrough Ranges） |
| 10 | **`4:3` / `3:4` 跨平台正片与分集系列封面** | [`poster_cover_composer.py`](poster_cover_composer.py) | 4K `4:3`（兼容 B站 `16:10` 安全带）与 `3:4`（抖音/小红书安全区 + `01 \| 章节名` 移动端缩略图大字系列）+ 拉普拉斯金字塔云层融合 |

---

## 逐项预览与运行命令

### 1. 五段式滚屏片尾与粒子汇聚（`end_credits_starlight.py`）
![五段式滚屏片尾与粒子汇聚](previews/end_credits_starlight.gif)

```bash
# 无外部素材试跑草稿（4 核约 4 秒出片）
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --draft --workers 4 -o /tmp/credits_demo.mp4

# 导出 JSON 配置模板，替换演职员分组、字幕与落版信息
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --init-config my_credits.json
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --config my_credits.json --audio bgm.wav -o my_credits.mp4
```

---

### 2. 16mm/35mm 胶片过场与放映机闪回（`make_projector_flashback.py` / `make_film_reel_transition.py`）
![16mm/35mm 胶片过场与放映机闪回](previews/film_projector_transition.gif)

```bash
# 生成独立放映机闪回过场素材（内置快门/马达音效）
.venv/bin/python tools/make_projector_flashback.py -o /tmp/projector_flashback.mp4

# 在两段视频之间插入胶片加速照片闪回转场
.venv/bin/python tools/make_film_reel_transition.py --v1 a.mp4 --v2 b.mp4 --photos ./photos_dir -o /tmp/film_reel.mp4
```

---

### 3. 粒子消散与磨砂玻璃气泡过场（`candle_starlight_transition.py`）
![粒子消散与磨砂玻璃气泡过场](previews/candle_starlight_transition.gif)

```bash
# 无外部素材试跑草稿（内置合成环境音与提示音）
.venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --draft --workers 3 -o /tmp/candle_demo.mp4

# 导出 JSON 自定义过渡文案与气泡内容
.venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --init-config my_candle.json
.venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --config my_candle.json -o my_candle.mp4
```

---

### 4. 2.39:1 宽银幕节拍硬切与三联屏模板（`cinematic_trailer_framework.py`）
![2.39:1 宽银幕节拍硬切与三联屏模板](previews/cinematic_trailer_framework.gif)

```bash
# 无外部素材试跑草稿（程序化舞台光效 + 70 BPM 合成鼓点）
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py --draft --workers 3 -o /tmp/trailer_demo.mp4

# 导出 JSON 自定义章节字幕、主标题与落版署名
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py --init-config my_trailer.json
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py --config my_trailer.json -o my_trailer.mp4
```

---

### 5. 动态歌词字幕与竖排扫光合成（`cinematic_lyrics_subtitles.py`）
![动态歌词字幕与竖排扫光合成](previews/cinematic_lyrics_subtitles.gif)

```bash
# 无外部素材试跑三套预设（横排扫光 / 能量辉光 / 右侧竖排）
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py --draft --workers 3 -o /tmp/lyrics_demo.mp4

# 导出 JSON 自定义字幕时间轴、配色预设与横/竖排模式
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py --init-config my_lyrics.json
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py --config my_lyrics.json -o my_lyrics.mp4
```

---

### 6. 16:9 全画幅单曲先导预告合成模板（`single_teaser_music_film.py`）
![16:9 全画幅单曲先导预告合成模板](previews/single_teaser_music_film.gif)

```bash
# 无外部素材试跑草稿（程序化暖调底图 + 时变低通滤波扫频与卷积混响合成音轨）
.venv/bin/python showcases/2026-12-22-birthday-special/single_teaser_music_film.py --draft --workers 3 -o /tmp/single_teaser_demo.mp4

# 导出 JSON 自定义曲名、下三分之一歌词、上线时间与分发平台
.venv/bin/python showcases/2026-12-22-birthday-special/single_teaser_music_film.py --init-config my_single_teaser.json
.venv/bin/python showcases/2026-12-22-birthday-special/single_teaser_music_film.py --config my_single_teaser.json --audio master.wav -o my_single_teaser.mp4
```

---

### 7. 跨平台多画幅封面与分集系列海报排版工具（`poster_cover_composer.py`）
![跨平台多画幅封面与分集系列海报排版工具](previews/poster_cover_composer.jpg)

```bash
# 无外部底图试跑 16:9 预告封面 / 4:3 横版封面 / 3:4 移动端大字分集系列封面
.venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --aspect 16:9 --logo assets/logo-dark.png -o /tmp/cover_16x9.png
.venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --aspect 4:3 --logo assets/logo-dark.png -o /tmp/cover_4x3.png
.venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --aspect 3:4 --chapter-num 01 --chapter-title 序曲开篇 --logo assets/logo-dark.png -o /tmp/cover_3x4_ch1.png

# 导出 JSON 自定义文案，并支持真实底图拉普拉斯金字塔融合延展与角落水印修复（--clean-corner-wm）
.venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --init-config my_cover.json
.venv/bin/python showcases/2026-12-22-birthday-special/poster_cover_composer.py --config my_cover.json --aspect 3:4 --bg-image stage.jpg --logo logo.png -o cover.png --out-jpg cover.jpg
```

---

### 8. 4K60fps 源视频 SRT 字幕叠加引擎（`tools/render_srt_subtitles.py`）
![4K60fps 源视频 SRT 字幕叠加引擎](previews/srt_video_subtitles.gif)

```bash
# 无外部素材试跑演示（横排斜体 / 透传跳过 / 右侧传统竖排混排）
.venv/bin/python tools/render_srt_subtitles.py --demo --draft --workers 3 -o /tmp/srt_demo.mp4

# 为真实源视频叠加标准 .srt 字幕，并指定已有硬字幕/过场段纯透传不叠字
.venv/bin/python tools/render_srt_subtitles.py --video input.mp4 --srt subs.srt --italic-deg 11 --passthrough "12.0-18.5,45.0-52.0" --workers 4 -o output_subbed.mp4
```
