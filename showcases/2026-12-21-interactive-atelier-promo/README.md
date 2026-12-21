# 线上创意工坊交互导览宣传片 — 3D 飞蝶串联、因果涟漪与 2D→3D 空间长廊模板索引

> **涵盖视频**：`2026-12-21` **线上创意工坊交互导览宣传片（横竖同源双版 4K 60fps HEVC）**  
> **出品**：星雲小工坊  
> **说明**：本目录收录本期宣传片 4K60fps 终版实装沉淀的 **3 套脱敏参数化交互导览与空间升维模板**。全部脚本均支持零外部素材直接试跑、`--init-config` / `--config` JSON 配置替换、`--aspect 16:9` & `9:16` 横竖同源双画幅输出，以及 `--res 4k --encoder hevc` 多核增量渲染。

---

## 模块总览

| # | 模块名称 | 脚本路径 | 技术说明 |
| :-: | :--- | :--- | :--- |
| 1 | **真 3D 飞蝶导览与因果涟漪 UI 交互合成模板** | [`butterfly_guided_ui_showcase.py`](butterfly_guided_ui_showcase.py) | 240Hz 三次 Hermite 样条 + S¹ 测地角速度限幅 3D 双翼飞蝶、`Touch → Ripple → +0.18s Animation` 因果交互时序、3D Y 轴翻卡与特写拉远运镜、点触起转黑胶唱盘与古铜金 Alpha 混合同心声波圆环、非线性加速弧线离场 |
| 2 | **一镜连贯叠牌画廊与横竖同源视差运镜模板** | [`dual_aspect_voyage_stack.py`](dual_aspect_voyage_stack.py) | 单一连续浮动镜头（消除每屏缩放重置顿挫）、飞蝶点触触发 `ease_in_out` 叠牌滑入与 GPS 坐标信息卡全连续交叉叠化（Cross-Dissolve）、单时间线 `16:9` 双栏 / `9:16` 居中安全区自适应 |
| 3 | **时间轴纵列涟漪唤醒与零点击飞行中 `2D → 3D` 星海长廊穿梭模板** | [`ripple_cascade_to_3d_corridor.py`](ripple_cascade_to_3d_corridor.py) | 沿时间轴纵列依次点出上行泛音涟漪逐一唤出名牌、零点击飞行途中 2D 名牌原位零误差（`< 0.01px`）内倾 `64°` 分列升维为 3D 走廊立牌（含黑曜石镜面倒影）、同轴衔接悬浮艺术画碑与星盘拱门、实测文本宽度贴合搜索框闪烁光标 |

---

## 逐项预览与运行命令

### 1. 真 3D 飞蝶导览与因果涟漪 UI 交互合成模板（`butterfly_guided_ui_showcase.py`）
![真 3D 飞蝶导览与因果涟漪 UI 交互合成模板](previews/butterfly_guided_ui_showcase.gif)

```bash
# 无外部素材试跑 16:9 横版或 9:16 竖版草稿
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py --draft --workers 3 -o /tmp/bf_ui_16x9.mp4
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py --aspect 9:16 --draft --workers 3 -o /tmp/bf_ui_9x16.mp4

# 导出 JSON 自定义文案并渲染 4K 60fps HEVC
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py --init-config my_ui.json
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/butterfly_guided_ui_showcase.py --config my_ui.json --res 4k --encoder hevc --workers 4 -o my_ui_4k60.mp4
```

---

### 2. 一镜连贯叠牌画廊与横竖同源视差运镜模板（`dual_aspect_voyage_stack.py`）
![一镜连贯叠牌画廊与横竖同源视差运镜模板](previews/dual_aspect_voyage_stack.gif)

```bash
# 无外部素材试跑横竖双版
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/dual_aspect_voyage_stack.py --draft --workers 2 -o /tmp/voyage_16x9.mp4
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/dual_aspect_voyage_stack.py --aspect 9:16 --draft --workers 2 -o /tmp/voyage_9x16.mp4

# 导出 JSON 自定义站点城市、坐标与寄语
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/dual_aspect_voyage_stack.py --init-config my_voyage.json
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/dual_aspect_voyage_stack.py --config my_voyage.json -o my_voyage.mp4
```

---

### 3. 时间轴纵列涟漪唤醒与零点击飞行中 `2D → 3D` 星海长廊穿梭模板（`ripple_cascade_to_3d_corridor.py`）
![时间轴纵列涟漪唤醒与零点击飞行中 2D->3D 星海长廊穿梭模板](previews/ripple_cascade_to_3d_corridor.gif)

```bash
# 无外部素材试跑横竖双版（纵列涟漪唤人 -> 飞行中自然 2D 转 3D 立牌走廊 -> 星海拱门 -> 贴合光标落版）
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/ripple_cascade_to_3d_corridor.py --draft --workers 2 -o /tmp/corridor_16x9.mp4
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/ripple_cascade_to_3d_corridor.py --aspect 9:16 --draft --workers 2 -o /tmp/corridor_9x16.mp4

# 导出 JSON 自定义团队名录与落版域名
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/ripple_cascade_to_3d_corridor.py --init-config my_corridor.json
.venv/bin/python showcases/2026-12-21-interactive-atelier-promo/ripple_cascade_to_3d_corridor.py --config my_corridor.json --res 4k --encoder hevc -o my_corridor_4k60.mp4
```
