# 2026 生日特别企划 — 视觉合成与转场模板索引

> **发布日期**：2026-12-22  
> **出品**：星雲小工坊  
> **说明**：本目录收录本期项目沉淀的 **5 套参数化合成与转场脚本**（已脱敏）。全部脚本支持无外部素材直接跑通草稿、JSON 配置注入、分段哈希增量缓存及多核并行渲染。

---

## 模块总览

| # | 模块名称 | 状态 | 脚本路径 | 技术说明 |
| :-: | :--- | :-: | :--- | :--- |
| 1 | **五段式滚屏片尾与粒子汇聚** | 🟢 已上线 | [`end_credits_starlight.py`](end_credits_starlight.py) | 开场渐显 + 中心焦段高亮滚屏演职员表 + 粒子向心汇聚字效 + 落版 Logo 合成 |
| 2 | **16mm/35mm 胶片过场与放映机闪回** | 🟢 已上线 | [`make_projector_flashback.py`](../../tools/make_projector_flashback.py) / [`make_film_reel_transition.py`](../../tools/make_film_reel_transition.py) | 胶片齿孔滚动、门框抖动、漏光闪烁（Light Leak）、加速闪回叠化与机械快门音效 |
| 3 | **粒子消散与磨砂玻璃气泡过场** | 🟢 已上线 | [`candle_starlight_transition.py`](candle_starlight_transition.py) | 暖光粒子消散转场 + 半透明磨砂 UI 气泡（含动态频谱波形条）+ 向心缩放汇聚过渡 |
| 4 | **2.39:1 宽银幕节拍硬切与三联屏模板** | 🟢 已上线 | [`cinematic_trailer_framework.py`](cinematic_trailer_framework.py) | 2.39:1 遮幅（Letterbox）+ 70 BPM 节拍硬切 + 三分屏（Triptych）+ 变形宽银幕水平眩光（Anamorphic Flare）+ 骤停定版字卡 |
| 5 | **动态歌词字幕与竖排扫光合成** | 🟢 已上线 | [`cinematic_lyrics_subtitles.py`](cinematic_lyrics_subtitles.py) | 多配色预设 + 音频能量驱动辉光 + 线性扫光遮罩（Sweep Light）+ 横排 / 竖排双版式字幕 |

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
