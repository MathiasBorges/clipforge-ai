"""Deterministic ASS (Advanced SubStation Alpha) word-by-word karaoke subtitle generator."""

from __future__ import annotations

from pathlib import Path

from clipforge.schemas import WordToken
from clipforge.timestamps import format_ass_timestamp


def _escape_ass(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def build_ass_subtitles(
    words: list[WordToken],
    *,
    play_res_x: int = 1080,
    play_res_y: int = 1920,
    font_name: str = "Arial",
    font_size: int = 68,
    margin_v: int = 360,
    max_words_per_line: int = 3,
    highlight_color: str = "&H0000D4FF",
    base_color: str = "&H00FFFFFF",
) -> str:
    """Build a complete ASS subtitle document highlighting the active word in each phrase chunk."""
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_res_x}\n"
        f"PlayResY: {play_res_y}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font_name},{font_size},{base_color},&H000000FF,&H00000000,&H80000000,"
        f"1,0,0,0,100,100,0,0,1,5,2,2,60,60,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    if not words:
        return header

    chunk_size = max(1, max_words_per_line)
    events: list[str] = []

    for i in range(0, len(words), chunk_size):
        chunk = words[i : i + chunk_size]
        for active_idx, active_word in enumerate(chunk):
            start_ts = format_ass_timestamp(active_word.start)
            end_sec = max(active_word.end, active_word.start + 0.08)
            end_ts = format_ass_timestamp(end_sec)

            parts: list[str] = []
            for j, tok in enumerate(chunk):
                escaped = _escape_ass(tok.word.upper())
                if j == active_idx:
                    parts.append(f"{{\\c{highlight_color}}}{escaped}{{\\c{base_color}}}")
                else:
                    parts.append(escaped)
            line_text = " ".join(parts)
            events.append(f"Dialogue: 0,{start_ts},{end_ts},Default,,0,0,0,,{line_text}")

    return header + "\n".join(events) + "\n"


def write_ass_file(words: list[WordToken], out_path: Path, **kwargs: object) -> Path:
    """Write generated ASS subtitles to disk."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    content = build_ass_subtitles(words, **kwargs)  # type: ignore[arg-type]
    out_path.write_text(content, encoding="utf-8")
    return out_path
