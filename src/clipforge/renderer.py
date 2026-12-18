"""Safe FFmpeg command builder and 9:16 vertical renderer (zero shell=True)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Literal

from clipforge.schemas import ValidatedClip, VideoMetadata
from clipforge.timestamps import format_timestamp_hms


def probe_video(video_path: Path) -> VideoMetadata:
    """Inspect source video dimensions, duration, and audio presence using ffprobe."""
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height:format=duration",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout)
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v_stream:
        raise RuntimeError(f"Nenhum stream de vídeo encontrado em {video_path}")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration = float(data.get("format", {}).get("duration") or 0.0)
    return VideoMetadata(
        width=int(v_stream["width"]),
        height=int(v_stream["height"]),
        duration_sec=duration,
        has_audio=has_audio,
    )


def _escape_filter_path(path: Path) -> str:
    """Escape Windows/POSIX path characters for FFmpeg filtergraph strings."""
    return path.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")


def build_ffmpeg_cut_command(
    source_video: Path,
    output_video: Path,
    clip: ValidatedClip,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    crop_mode: Literal["center", "smart_upper", "letterbox"] = "smart_upper",
    ass_subtitle_path: Path | None = None,
) -> list[str]:
    """Construct an argv list for FFmpeg without shell interpolation."""
    if crop_mode == "letterbox":
        vf_chain = [
            f"scale={width}:{height}:force_original_aspect_ratio=decrease",
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black",
        ]
    elif crop_mode == "smart_upper":
        # Bias vertical crop slightly upward (y = 0.25 * excess) to preserve speaker head/eyes
        vf_chain = [
            f"scale={width}:{height}:force_original_aspect_ratio=increase",
            f"crop={width}:{height}:(iw-{width})/2:(ih-{height})*0.25",
        ]
    else:
        vf_chain = [
            f"scale={width}:{height}:force_original_aspect_ratio=increase",
            f"crop={width}:{height}",
        ]

    vf_chain.append(f"fps={fps}")
    if ass_subtitle_path is not None:
        vf_chain.append(f"ass='{_escape_filter_path(ass_subtitle_path)}'")

    return [
        "ffmpeg",
        "-y",
        "-ss",
        format_timestamp_hms(clip.start_sec),
        "-to",
        format_timestamp_hms(clip.end_sec),
        "-i",
        str(source_video),
        "-vf",
        ",".join(vf_chain),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(output_video),
    ]


def render_clip(
    source_video: Path,
    output_video: Path,
    clip: ValidatedClip,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    crop_mode: Literal["center", "smart_upper", "letterbox"] = "smart_upper",
    ass_subtitle_path: Path | None = None,
) -> Path:
    """Execute FFmpeg to produce the vertical 9:16 clip."""
    output_video.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_ffmpeg_cut_command(
        source_video,
        output_video,
        clip,
        width=width,
        height=height,
        fps=fps,
        crop_mode=crop_mode,
        ass_subtitle_path=ass_subtitle_path,
    )
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou (code={res.returncode}): {res.stderr[-1500:]}")
    return output_video
