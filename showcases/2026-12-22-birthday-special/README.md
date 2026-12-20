# 2026 生日祝福特别企划 — 同款特效导览（含实景动图预览）

> **发布日期**：2026-12-22  
> **出品**：星雲小工坊  
> **说明**：本目录收录本期视频中使用的 **全部 5 套特色视觉效果（脱敏可复现版）**。每款均支持 **零外部素材直接试跑**、JSON 自定义文案/配色、多核并行增量渲染与每核实时进度看板。

---

## 本期全部 5 款视觉效果一览

| # | 效果模块 | 状态 | 脚本路径 | 核心视觉特点 |
| :-: | :--- | :-: | :--- | :--- |
| 1 | **星海五段式片尾报幕** | 🟢 已上线 | [`end_credits_starlight.py`](end_credits_starlight.py) | 献词渐显 + 宽平顶高亮慢速滚动名单 + 发光艺术字星海旋聚 + 压轴寄语 + 厂牌落版 |
| 2 | **老放映机 & 胶片闪回转场** | 🟢 已上线 | [`make_projector_flashback.py`](../../tools/make_projector_flashback.py) / [`make_film_reel_transition.py`](../../tools/make_film_reel_transition.py) | 16mm/35mm 胶片齿孔滚动、漏光闪烁、加速照片闪回与复古机械音效 |
| 3 | **暖调烛火化星尘 & 磨砂语音气泡转场** | 🟢 已上线 | [`candle_starlight_transition.py`](candle_starlight_transition.py) | 暖金烛火吹散化星尘 + 6 条动态声波磨砂玻璃语音气泡 + 汇流「▶ 正在播放」 |
| 4 | **30s 影院级悬念预告片框架** | 🟢 已上线 | [`cinematic_trailer_framework.py`](cinematic_trailer_framework.py) | 2.39:1 宽银幕遮幅 + 70 BPM 节拍硬切 + 三联屏 + 变形炫光 + 骤停 Drop 揭晓大卡 |
| 5 | **影视级场景化歌词字幕动效** | 🟢 已上线 | [`cinematic_lyrics_subtitles.py`](cinematic_lyrics_subtitles.py) | 多情绪主题配色 + 音频能量脉冲 + 流光扫光 + 诗意右侧竖排/横排双排版 |

---

## 逐项实景动图预览与一键复现

### 1. 星海五段式片尾报幕（`end_credits_starlight.py`）
![星海五段式片尾报幕动图预览](previews/end_credits_starlight.gif)

```bash
# 零外部素材试跑草稿（4 核约 4 秒出片）
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --draft --workers 4 -o /tmp/credits_demo.mp4

# 导出 JSON 配置模板，替换为自己的分组名单、祝福词与落版署名
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --init-config my_credits.json
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --config my_credits.json --audio bgm.wav -o my_credits.mp4
```

---

### 2. 复古老放映机 & 胶片闪回转场（`make_projector_flashback.py` / `make_film_reel_transition.py`）
![老放映机与胶片闪回转场动图预览](previews/film_projector_transition.gif)

```bash
# 生成独立老放映机闪回过场（内置复古机械音效）
.venv/bin/python tools/make_projector_flashback.py -o /tmp/projector_flashback.mp4

# 两段视频之间插入老胶片加速照片闪回转场
.venv/bin/python tools/make_film_reel_transition.py --v1 a.mp4 --v2 b.mp4 --photos ./photos_dir -o /tmp/film_reel.mp4
```

---

### 3. 暖调烛火化星尘 & 磨砂语音气泡转场（`candle_starlight_transition.py`）
![暖调烛火化星尘与磨砂语音气泡转场动图预览](previews/candle_starlight_transition.gif)

```bash
# 零素材试跑草稿（内置合成暖调氛围与气泡提示音）
.venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --draft --workers 3 -o /tmp/candle_demo.mp4

# 导出 JSON 自定义寄语与 6 条语音气泡文案
.venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --init-config my_candle.json
.venv/bin/python showcases/2026-12-22-birthday-special/candle_starlight_transition.py --config my_candle.json -o my_candle.mp4
```

---

### 4. 30s 影院级悬念预告片框架（`cinematic_trailer_framework.py`）
![30s 影院级悬念预告片框架动图预览](previews/cinematic_trailer_framework.gif)

```bash
# 零素材试跑草稿（内置电影感舞台光效与 70 BPM 悬念节拍音效）
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py --draft --workers 3 -o /tmp/trailer_demo.mp4

# 导出 JSON 自定义章节标题、片名大卡与出品署名
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py --init-config my_trailer.json
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_trailer_framework.py --config my_trailer.json -o my_trailer.mp4
```

---

### 5. 影视级场景化歌词字幕动效（`cinematic_lyrics_subtitles.py`）
![影视级场景化歌词字幕动效动图预览](previews/cinematic_lyrics_subtitles.gif)

```bash
# 零素材试跑三主题（星海横排流光 / 暖金脉冲 / 诗意右侧竖排）草稿
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py --draft --workers 3 -o /tmp/lyrics_demo.mp4

# 导出 JSON 自定义歌词时间轴、配色主题与横/竖排布局
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py --init-config my_lyrics.json
.venv/bin/python showcases/2026-12-22-birthday-special/cinematic_lyrics_subtitles.py --config my_lyrics.json -o my_lyrics.mp4
```
