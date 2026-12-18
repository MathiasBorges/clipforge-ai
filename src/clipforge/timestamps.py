"""Timestamp parsing and formatting helpers (MM:SS, HH:MM:SS, ASS subtitles)."""

from __future__ import annotations

import re

_HMS_RE = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$")


def parse_timestamp(value: str | int | float) -> float:
    """Convert seconds or MM:SS / HH:MM:SS string into float seconds."""
    if isinstance(value, (int, float)):
        if value < 0:
            raise ValueError(f"Timestamp negativo inválido: {value}")
        return float(value)

    raw = str(value).strip()
    if not raw:
        raise ValueError("Timestamp vazio")

    try:
        numeric = float(raw)
        if numeric < 0:
            raise ValueError(f"Timestamp negativo inválido: {raw}")
        return numeric
    except ValueError:
        pass

    match = _HMS_RE.match(raw)
    if not match:
        raise ValueError(f"Formato de timestamp inválido: {raw!r}")
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = float(match.group(3))
    if minutes >= 60 or seconds >= 60:
        raise ValueError(f"Minutos/segundos fora do intervalo em timestamp: {raw!r}")
    return hours * 3600.0 + minutes * 60.0 + seconds


def format_timestamp_hms(seconds: float) -> str:
    """Format float seconds as HH:MM:SS.mmm for FFmpeg."""
    clamped = max(0.0, float(seconds))
    total_ms = int(round(clamped * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def format_ass_timestamp(seconds: float) -> str:
    """Format float seconds as H:MM:SS.cc (centiseconds) for ASS subtitles."""
    clamped = max(0.0, float(seconds))
    total_cs = int(round(clamped * 100))
    hours, rem = divmod(total_cs, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"
