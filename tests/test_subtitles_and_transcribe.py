"""Unit tests for timestamps, word normalization, and ASS karaoke subtitle generation."""

from __future__ import annotations

from clipforge.subtitles import build_ass_subtitles
from clipforge.timestamps import format_ass_timestamp, format_timestamp_hms, parse_timestamp
from clipforge.transcriber import normalize_word_tokens


def test_timestamp_parsing_and_formatting() -> None:
    assert parse_timestamp("01:30") == 90.0
    assert parse_timestamp("01:02:03.5") == 3723.5
    assert format_timestamp_hms(90.25) == "00:01:30.250"
    assert format_ass_timestamp(65.42) == "0:01:05.42"


def test_normalize_word_tokens_merges_currency_and_punctuation() -> None:
    raw = [
        {"word": "Custa", "start": 0.1, "end": 0.4},
        {"word": "R", "start": 0.4, "end": 0.5},
        {"word": "$100", "start": 0.5, "end": 0.8},
        {"word": "!", "start": 0.8, "end": 0.85},
    ]
    tokens = normalize_word_tokens(raw)
    assert [t.word for t in tokens] == ["Custa", "R$100!"]
    assert tokens[1].start == 0.4
    assert tokens[1].end == 0.85


def test_build_ass_subtitles_generates_word_highlight_events() -> None:
    words = normalize_word_tokens(
        [
            {"word": "Engenharia", "start": 0.0, "end": 0.4},
            {"word": "de", "start": 0.4, "end": 0.6},
            {"word": "IA", "start": 0.6, "end": 1.0},
        ]
    )
    ass = build_ass_subtitles(words, max_words_per_line=3)
    assert "[V4+ Styles]" in ass
    assert "PlayResX: 1080" in ass
    assert "PlayResY: 1920" in ass
    assert ass.count("Dialogue: 0,") == 3
    assert "{\\c&H0000D4FF}ENGENHARIA{\\c&H00FFFFFF}" in ass
