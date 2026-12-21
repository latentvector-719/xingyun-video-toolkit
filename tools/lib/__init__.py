# -*- coding: utf-8 -*-
"""星雲小工坊共享剪辑与渲染基础库（tools.lib）。"""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def project_path(*parts: str) -> str:
    """基于项目根目录拼接绝对路径，确保脚本从任意工作目录拉起都能定位素材。"""
    return os.path.join(PROJECT_ROOT, *parts)


from .audio_dsp import (
    convolve_hall_reverb,
    normalize_peak,
    synth_riser,
    synth_sub_pulse,
    time_varying_lowpass,
)
from .compositing import (
    Sprite,
    add_glow_points,
    blit_sprite,
    blit_sprite_uint8,
    blur_sprite,
    camera_shake,
    chromatic_aberration,
    draw_four_point_star,
    ease_in_out,
    ease_out,
    glow_sprite,
    load_logo_sprite,
    scale_sprite,
    seg_progress,
    smoothstep,
    tight_crop_rgba,
    to_sprite,
)
from .inpaint import (
    WatermarkCleaner,
    inpaint_bright_strokes,
)
from .cover_wall import (
    CoverWallBackground,
    covers_dir_fingerprint,
    list_cover_images,
)
from .ffmpeg_utils import (
    close_video_writer,
    compute_audio_rms,
    concat_and_mux,
    detect_hw_encoder,
    get_ffmpeg,
    load_audio_mono,
    open_video_writer,
    resolve_encoder,
)
from .fonts import (
    BUNDLED_BRUSH_FALLBACKS,
    BUNDLED_FONT_DIR,
    FONT_BOLD,
    FONT_BRUSH,
    FONT_FLOW,
    FONT_KAI,
    FONT_REG,
    FONT_SERIF_LIGHT,
    FONT_SYM,
    FONT_THIN,
    FONT_WENKAI,
    FONT_YOZAI,
    font_for_char,
    get_font,
    has_glyph,
    pick_font,
    pick_system_font,
    render_gradient_text,
    render_text_image,
    shear_rgba_italic,
)
from .incremental import (
    IncrementalRenderer,
    RenderProfile,
    SegmentProgress,
    SegmentSpec,
    add_incremental_args,
    build_render_profile,
    compute_segment_hash,
    file_fingerprint,
    parse_segments_arg,
    resolve_workers,
)
from .media import (
    VideoInfo,
    extract_frames,
    load_audio_stereo,
    make_vignette,
    probe_duration,
    probe_video,
    write_wav_stereo,
)

__all__ = [
    # paths
    "PROJECT_ROOT",
    "project_path",
    # ffmpeg_utils
    "get_ffmpeg",
    "detect_hw_encoder",
    "resolve_encoder",
    "open_video_writer",
    "close_video_writer",
    "load_audio_mono",
    "compute_audio_rms",
    "concat_and_mux",
    # incremental
    "IncrementalRenderer",
    "RenderProfile",
    "SegmentProgress",
    "SegmentSpec",
    "add_incremental_args",
    "build_render_profile",
    "parse_segments_arg",
    "resolve_workers",
    "compute_segment_hash",
    "file_fingerprint",
    # fonts
    "BUNDLED_FONT_DIR",
    "BUNDLED_BRUSH_FALLBACKS",
    "FONT_REG",
    "FONT_BOLD",
    "FONT_THIN",
    "FONT_FLOW",
    "FONT_KAI",
    "FONT_BRUSH",
    "FONT_WENKAI",
    "FONT_YOZAI",
    "FONT_SERIF_LIGHT",
    "FONT_SYM",
    "pick_font",
    "pick_system_font",
    "get_font",
    "has_glyph",
    "font_for_char",
    "shear_rgba_italic",
    "render_text_image",
    "render_gradient_text",
    # audio_dsp
    "time_varying_lowpass",
    "convolve_hall_reverb",
    "synth_sub_pulse",
    "synth_riser",
    "normalize_peak",
    # compositing
    "Sprite",
    "smoothstep",
    "ease_out",
    "ease_in_out",
    "seg_progress",
    "to_sprite",
    "tight_crop_rgba",
    "load_logo_sprite",
    "glow_sprite",
    "scale_sprite",
    "blit_sprite",
    "blit_sprite_uint8",
    "blur_sprite",
    "chromatic_aberration",
    "camera_shake",
    "draw_four_point_star",
    "add_glow_points",
    # inpaint
    "WatermarkCleaner",
    "inpaint_bright_strokes",
    # cover_wall
    "CoverWallBackground",
    "list_cover_images",
    "covers_dir_fingerprint",
    # media
    "VideoInfo",
    "probe_video",
    "probe_duration",
    "extract_frames",
    "load_audio_stereo",
    "write_wav_stereo",
    "make_vignette",
]
