# 2026 生日祝福特别企划 — 同款特效导览

> **发布日期**：2026-12-22  
> **出品**：星雲小工坊  
> **说明**：本目录收录本期生日祝福视频中使用的特色视觉效果（脱敏可复现版），方便创作者直接复用或二次改造。

---

## 本期包含的视觉效果清单

| 效果模块 | 状态 | 脚本路径 | 视觉特点与复现方式 |
| :--- | :---: | :--- | :--- |
| **星海五段式片尾报幕** | 🟢 已上线 | [`end_credits_starlight.py`](end_credits_starlight.py) | 献词渐显 + 宽平顶高亮慢速滚动主创名单 + 发光艺术字星海旋聚 + 压轴寄语 + 厂牌徽章落版；支持封面墙动态背景与 BGM 自动淡入淡出 |
| **老放映机 & 胶片闪回转场** | 🟢 已上线 | [`../../tools/make_film_reel_transition.py`](../../tools/make_film_reel_transition.py) / [`make_projector_flashback.py`](../../tools/make_projector_flashback.py) | 16mm/35mm 胶片齿孔滚动、漏光闪烁、加速照片闪回与复古机械音效 |
| **暖调烛火 / 孔明灯一镜到底转场** | 🟡 整理脱敏中 | _敬请期待_ | 暖调烛火微光化作星尘 / 胶片孔明灯 3D 衔接转场 |
| **30s 影院级悬念预告片框架** | 🟡 整理脱敏中 | _敬请期待_ | 节拍网格硬切 + 三联屏 + 2.39:1 变宽炫光 + 闷音到高潮放开的音效设计 |
| **影视级场景化歌词字幕动效** | 🟡 整理脱敏中 | _敬请期待_ | 多情绪色彩主题 + 音频能量联动 + 单向漂移与流光扫光 |

---

## 快速试跑本期已上线特效

```bash
# 1. 零外部素材试跑「星海五段式片尾报幕」草稿（4 核约 4 秒出片）
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --draft --workers 4 -o /tmp/credits_demo.mp4

# 2. 导出配置模板，替换为自己的分组名单、祝福词与落版署名
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --init-config my_credits.json
.venv/bin/python showcases/2026-12-22-birthday-special/end_credits_starlight.py --config my_credits.json --audio bgm.wav -o my_credits.mp4
```
