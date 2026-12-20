# 精品特效模板库（`templates/`）

本目录沉淀自真实视频项目的代表性渲染脚本，已全部**脱敏并参数化**，支持通过 JSON 配置文件或命令行参数快速替换文案、名单与素材，亦可在**零外部素材**下直接运行生成预览成片。

| 模板 | 适用场景 | 核心视觉特性 | 快速试跑 |
| :--- | :--- | :--- | :--- |
| [`end_credits_starlight.py`](end_credits_starlight.py) | 片尾报幕 / 致谢名单 / 活动回顾 | 5 段式结构：献词 + 宽平顶高亮慢速滚动名单 + 发光艺术字星海旋聚 + 寄语凝聚 + 厂牌落版（可选封面墙背景与 BGM 混音） | `.venv/bin/python templates/end_credits_starlight.py --draft --workers 2` |

> 使用 `--init-config my_credits.json` 可一键导出可编辑的配置模板，改完文案后通过 `--config my_credits.json` 直接渲染。
