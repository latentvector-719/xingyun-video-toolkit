#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键初始化新剪辑项目目录骨架与标准 Video-as-Code 渲染脚本模板。

用法：
  # 初始化新项目骨架（创建 raw/history, assets, output, docs, scripts 与 PROJECT.md）
  .venv/bin/python tools/init_project.py 2027-newyear-mv --title "2027 新年特别企划"

  # 顺便在 <project>/scripts/ 生成一个已接入多核增量与每核进度条的标准渲染脚本模板
  .venv/bin/python tools/init_project.py 2027-newyear-mv --title "2027 新年特别企划" --script render_main
"""
from __future__ import annotations

import argparse
import datetime
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from lib import PROJECT_ROOT, project_path

_PROJECT_MD_TMPL = """# {title}（`{slug}/`）

> **创建日期**：{today}  
> **状态**：🟡 进行中

## 一、核心素材（`raw/` & `assets/`，本地管理不入 Git）

| 文件 | 规格 / 时长 | 说明 |
| :--- | :---: | :--- |
| _待入库_ | — | — |

## 二、专用渲染脚本（`scripts/`，随 Git 追踪）

| 脚本 | 用途 |
| :--- | :--- |
| _待添加_ | — |

## 三、成品交付（`output/`，本地管理不入 Git）

| 文件 | 状态 | 说明 |
| :--- | :---: | :--- |
| _待输出_ | — | — |

## 四、变更记录

- **{today}**：初始化项目目录骨架。
"""

_SCRIPT_TMPL = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""{title} — 标准分段增量多核渲染脚本模板。"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(_SCRIPT_DIR)), "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from lib import (
    IncrementalRenderer,
    SegmentProgress,
    SegmentSpec,
    add_incremental_args,
    build_render_profile,
    close_video_writer,
    open_video_writer,
    parse_segments_arg,
    project_path,
)


def _render_seg(out_path: str, width: int, height: int, fps: int, n_frames: int, encoder: str, draft: bool) -> None:
    proc = open_video_writer(
        out_path, width, height, fps,
        crf=20 if draft else 16,
        preset="veryfast" if draft else "medium",
        gop=fps,
        encoder=encoder,
    )
    prog = SegmentProgress(out_path, n_frames)
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    try:
        for i in range(n_frames):
            proc.stdin.write(frame.tobytes())
            prog.update(i + 1)
    finally:
        close_video_writer(proc)


def main() -> None:
    ap = argparse.ArgumentParser(description="{title} 渲染脚本")
    ap.add_argument("-o", "--output", default=project_path("{slug}", "output", "{script_name}.mp4"))
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=30)
    add_incremental_args(ap)
    a = ap.parse_args()

    prof = build_render_profile(a, width=a.width, height=a.height, fps=a.fps)
    specs = [
        SegmentSpec(
            name=f"seg{{k}}",
            fingerprint={{"w": prof.width, "h": prof.height, "fps": prof.fps, "seg": k}},
            worker_fn=_render_seg,
            worker_args=(prof.width, prof.height, prof.fps, prof.fps * 3, prof.encoder, prof.draft),
        )
        for k in (1, 2)
    ]
    renderer = IncrementalRenderer(a.output, cache_dir=a.cache_dir or None)
    renderer.run(specs, only_segments=parse_segments_arg(a.segments), force=a.force, workers=prof.workers)


if __name__ == "__main__":
    main()
'''


def init_project(slug: str, title: str, script_name: str = "") -> str:
    base = project_path(slug)
    for sub in ("raw/history", "assets", "output", "docs", "scripts"):
        os.makedirs(os.path.join(base, sub), exist_ok=True)

    today = datetime.date.today().isoformat()
    proj_md = os.path.join(base, "PROJECT.md")
    if not os.path.exists(proj_md):
        with open(proj_md, "w", encoding="utf-8") as f:
            f.write(_PROJECT_MD_TMPL.format(title=title, slug=slug, today=today))

    if script_name:
        clean = script_name[:-3] if script_name.endswith(".py") else script_name
        sp = os.path.join(base, "scripts", f"{clean}.py")
        if not os.path.exists(sp):
            with open(sp, "w", encoding="utf-8") as f:
                f.write(_SCRIPT_TMPL.format(title=title, slug=slug, script_name=clean))
            print(f"Created script template: {sp}")

    print(f"Initialized project: {base}")
    return base


def main() -> None:
    ap = argparse.ArgumentParser(description="初始化标准剪辑项目目录骨架（Video-as-Code）")
    ap.add_argument("slug", help="项目目录名（如 2027-newyear-mv）")
    ap.add_argument("--title", default="", help="项目中文标题")
    ap.add_argument("--script", default="", help="可选：顺便在 scripts/ 下生成标准多核渲染脚本模板名")
    a = ap.parse_args()
    init_project(a.slug, a.title or a.slug, script_name=a.script)


if __name__ == "__main__":
    main()
