"""Word-level transcription normalization and multi-provider ASR helpers."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import httpx

from clipforge.schemas import WordToken

_PUNCT_ONLY_RE = re.compile(r"^[.,!?;:%)\]]+$")


def normalize_word_tokens(raw_words: list[dict[str, Any] | WordToken]) -> list[WordToken]:
    """Merge split currency markers ('R' + '$') and stray punctuation while enforcing monotonic timestamps."""
    merged: list[WordToken] = []
    idx = 0
    items = [w.model_dump() if isinstance(w, WordToken) else dict(w) for w in raw_words]

    while idx < len(items):
        curr = items[idx]
        text = str(curr.get("word") or "").strip()
        if not text:
            idx += 1
            continue
        start = max(0.0, float(curr.get("start", 0.0)))
        end = max(start, float(curr.get("end", start)))

        # Merge "R" + "$" -> "R$"
        if text == "R" and idx + 1 < len(items) and str(items[idx + 1].get("word", "")).strip().startswith("$"):
            nxt = items[idx + 1]
            text = "R" + str(nxt.get("word", "")).strip()
            end = max(end, float(nxt.get("end", end)))
            idx += 2
        else:
            idx += 1

        # Attach orphan punctuation to previous word
        if merged and _PUNCT_ONLY_RE.match(text):
            prev = merged[-1]
            merged[-1] = WordToken(word=prev.word + text, start=prev.start, end=max(prev.end, end))
            continue

        if merged and start < merged[-1].start:
            start = merged[-1].start
            end = max(end, start)

        merged.append(WordToken(word=text, start=round(start, 3), end=round(end, 3)))

    return merged


def extract_audio_mp3(video_path: Path, out_path: Path | None = None) -> Path:
    """Extract lightweight 16kHz mono MP3 for fast cloud ASR upload."""
    mp3_path = out_path or video_path.with_suffix(".mp3")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(mp3_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return mp3_path


def transcribe_via_groq(audio_path: Path, *, language: str = "pt", model: str = "whisper-large-v3-turbo") -> list[WordToken]:
    """Call Groq OpenAI-compatible audio transcription endpoint for word-level timestamps."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY não configurada.")

    with audio_path.open("rb") as fh:
        resp = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            data={
                "model": model,
                "language": language,
                "response_format": "verbose_json",
                "timestamp_granularities[]": "word",
            },
            files={"file": (audio_path.name, fh, "audio/mpeg")},
            timeout=120.0,
        )
    resp.raise_for_status()
    payload = resp.json()
    return normalize_word_tokens(payload.get("words") or [])
