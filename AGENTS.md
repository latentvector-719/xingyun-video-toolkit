# Video-as-Code 视频剪辑工作区通用规范（AI 协同版）

本规范沉淀自星雲小工坊的长期实战经验，适用于任何基于本工具库开展的 **Video-as-Code（代码即视频工程）** 项目。

## 1. 目录架构：通用工具与单次项目严格分离

- **根目录 `tools/`（全局通用，跨项目复用）**：共享基础库 `tools/lib/`、通用 CLI 脚本与字体清单 `tools/fonts/FONTS.md`。
- **独立项目目录 `<project>/`**：
  - `scripts/`：仅属于该项目的专用渲染脚本（导入根目录 `tools/lib`），随 Git 追踪；
  - `docs/`：分镜设计、字幕文稿与审片记录（纯文本 `.md` 随 Git 追踪）；
  - `raw/`（含 `history/`）、`assets/`、`output/`：原始素材、静态贴图与成品导出，全部通过 `.gitignore` 排除，不入 Git。
- **低 Token 文档分层**：根目录 `PROJECT_INDEX.md` 仅作轻量路由表，`TOOLS.md` 仅作紧凑速查表；各项目细节独立维护在 `<project>/PROJECT.md`。

## 2. Video-as-Code Git 版本控制与回滚规范

- **改完即提交**：每次完成渲染脚本的新增、参数精修或特效改动后及时 `git commit`，重要定稿打 `git tag`。
- **回滚统一走 Git**：需要复现历史某一版渲染效果时，通过 `git checkout <commit/tag>` 找回当时脚本重渲，禁止通过复制大量 `*_v1.py` / `*_v2.py` 副本管理版本。
- **严禁提交大文件**：视频、音频、压缩包、PDF、图片贴图、字体二进制与 `.cache_*/` 缓存均不入库。

## 3. 默认分段增量渲染与全环境多核进度条

- 所有渲染脚本默认接入 `tools/lib/incremental.py`（`IncrementalRenderer` + `SegmentSpec` + `SegmentProgress` + `add_incremental_args`），支持按段哈希缓存与 `--segments` 局部重渲；
- 无论在 TTY 终端还是非 TTY 后台/日志环境拉起，均实时展示总进度条及每一核 `[Core k/N]` 的帧进度、fps 与剩余时间；
- 所有默认路径通过 `lib.project_path(...)` 解析，字体通过 `lib.fonts` 跨平台自动回退，确保任意目录拉起均可运行。

## 4. 剪辑构图红线：严禁裁脸或截断脖子

- 任何缩放、裁剪、分屏、宽银幕遮幅或转场画面构图，**严禁把人物的脸裁掉半张，或从脖子、下巴、额头处生硬截断人物**；
- 渲染后优先使用 `tools/inspect_video.py --grid` 抽帧拼图核验构图；若素材画幅确实无法避免裁脸，优先更换素材或先与创作者确认。

## 5. 硬件资源最大化与性能加速

- 优先采用多核进程并行渲染 + `--draft` 极速审片验证；
- 支持核显/独显硬件编码（如 QSV / VAAPI）时优先启用，软编时充分利用多线程与 NumPy/OpenCV 向量化、静态层预渲染缓存与 FFmpeg 关键帧快寻（`-ss` 置于 `-i` 前）。
