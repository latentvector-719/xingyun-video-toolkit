# 星雲小工坊字体清单（`tools/fonts/`）

为保持 Git 仓库轻量，字体二进制文件（共约 154 MB）已通过 `.gitignore` 排除，仅保留本清单以便在新环境中核对与恢复。

## 当前工作区已配置的 17 款开源中文字体

| 字体文件 | 大小 | 主要用途 / 回退角色 |
| :--- | :---: | :--- |
| `LXGWWenKai-Regular.ttf` | 25 MB | `FONT_REG` / `FONT_BOLD`（Linux 正体回退）/ 霞鹜文楷 |
| `SourceHanSerifSC-Light.otf` | 24 MB | `FONT_THIN` 细体 / 思源宋体 Light |
| `Yozai-Regular.ttf` | 15 MB | 手写体备选（悠哉字体） |
| `Slideqiuhong-Regular.ttf` | 15 MB | 艺术标题体（秋鸿） |
| `Slidexiaxing-Regular.ttf` | 9.6 MB | `FONT_FLOW` 飘逸书法/歌词主字体（夏行） |
| `Slidechunfeng-Regular.ttf` | 9.2 MB | 飘逸书法备选（春风） |
| `ChenYuluoyan-2.0-Thin.ttf` | 9.1 MB | 纤细手写体（辰宇落雁体） |
| `ZCOOLQingKeHuangYou-Regular.ttf` | 8.0 MB | 站酷庆科黄油体 |
| `ZCOOLXiaoWei-Regular.ttf` | 6.1 MB | 站酷小薇体 |
| `JasonHandwriting3.ttf` | 5.9 MB | 杰森手写体 3 |
| `MaShanZheng-Regular.ttf` | 5.6 MB | `FONT_BRUSH` 马善政毛笔楷书（全局兜底） |
| `JasonHandwriting2.ttf` | 5.2 MB | `FONT_KAI` 行楷/手写体 |
| `LongCang-Regular.ttf` | 5.0 MB | 龙藏手写体（第一 Part 字幕专用） |
| `LiuJianMaoCao-Regular.ttf` | 4.8 MB | 钟齐流江毛草（第一 Part 字幕专用） |
| `ZhiMangXing-Regular.ttf` | 3.9 MB | 芝麻行书（第一 Part 字幕专用） |
| `SmileySans-Oblique.ttf` | 2.6 MB | 得意黑（斜体标题备选） |
| `ZCOOLKuaiLe-Regular.ttf` | 1.5 MB | 站酷快乐体 |

> 字体自动回退逻辑见 [tools/lib/fonts.py](../lib/fonts.py)：优先读取系统字体目录，缺失时自动回退至 `tools/fonts/` 对应风格字体。
