"""Tests for FFmpeg command construction, copywriter, Gemini mock analyzer, and SQLite catalog."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from clipforge.analyzer import analyze_video_with_gemini, build_offline_clip_plan
from clipforge.copywriter import build_publish_pack
from clipforge.guardrails import validate_clip_plan
from clipforge.renderer import build_ffmpeg_cut_command
from clipforge.schemas import ValidatedClip, WordToken
from clipforge.storage import ClipForgeStorage


def test_ffmpeg_command_builder_uses_safe_argv_and_crop_modes(tmp_path: Path) -> None:
    clip = ValidatedClip(
        clip_id="clip_01",
        start_sec=12.0,
        end_sec=42.0,
        duration_sec=30.0,
        category="tutorial",
        hook_reason="Abre direto no código.",
        headline="Pydantic v2 na prática",
        title="Como validar LLMs com Pydantic v2",
        caption="Resumo técnico.",
        tags=["python", "ia"],
    )
    ass_file = tmp_path / "clip_01.ass"
    ass_file.write_text("[Script Info]\n", encoding="utf-8")

    cmd = build_ffmpeg_cut_command(
        tmp_path / "source.mp4",
        tmp_path / "out.mp4",
        clip,
        crop_mode="smart_upper",
        ass_subtitle_path=ass_file,
    )
    assert cmd[0] == "ffmpeg"
    assert "-ss" in cmd and "00:00:12.000" in cmd
    assert "-to" in cmd and "00:00:42.000" in cmd
    vf_arg = cmd[cmd.index("-vf") + 1]
    assert "crop=1080:1920" in vf_arg
    assert "ass='" in vf_arg


def test_publish_pack_is_generic_and_configurable() -> None:
    clip = ValidatedClip(
        clip_id="clip_02",
        start_sec=60.0,
        end_sec=95.0,
        duration_sec=35.0,
        category="insight",
        hook_reason="Conclusão forte.",
        headline="Travas determinísticas",
        title="Por que usar guardrails em agentes",
        caption="Validação determinística evita falhas silenciosas.",
        tags=["ai", "python"],
    )
    md = build_publish_pack(clip, {"channel_name": "Tech Lab", "default_cta": "Siga para mais aulas."})
    assert "Tech Lab" in md
    assert "Siga para mais aulas." in md
    assert "#ai" in md
    assert "levy" not in md.lower()


def test_mocked_gemini_analyzer_offline_fallback_and_sqlite_storage(tmp_path: Path) -> None:
    fake_plan = {
        "source_summary": "Aula sobre servidores MCP em Python.",
        "language": "pt",
        "clips": [
            {
                "clip_id": "clip_01",
                "start_time": "00:30",
                "end_time": "01:05",
                "category": "tutorial",
                "hook_reason": "Mostra arquitetura MCP em 35 segundos.",
                "headline": "Servidor MCP em Python",
                "title": "Construindo um servidor MCP do zero",
                "caption": "Explicação objetiva sobre ferramentas tipadas no protocolo MCP.",
                "tags": ["mcp", "python"],
            }
        ],
    }

    class FakeInteractions:
        def create(self, **kwargs):
            assert kwargs["model"] == "gemini-4-hydrogen"
            return SimpleNamespace(output_text=json.dumps(fake_plan))

    plan, model_used = analyze_video_with_gemini(
        youtube_url="https://www.youtube.com/watch?v=example123",
        genai_client=SimpleNamespace(interactions=FakeInteractions()),
    )
    assert model_used == "gemini-4-hydrogen"
    report = validate_clip_plan(plan, video_duration_sec=600.0)
    assert len(report.accepted) == 1

    # Also test offline transcript-based fallback
    words = [WordToken(word=f"palavra{i}", start=i * 0.5, end=i * 0.5 + 0.4) for i in range(80)]
    offline_plan = build_offline_clip_plan(words, video_duration_sec=45.0, max_cuts=2)
    assert len(offline_plan.clips) >= 1

    # Persist to SQLite
    db = ClipForgeStorage(tmp_path / "clipforge.db")
    db.save_job(job_id="job_01", source_ref="aula_mcp.mp4", model_used=model_used, duration_sec=600.0, report=report)
    jobs = db.list_jobs()
    assert len(jobs) == 1
    assert jobs[0]["accepted_count"] == 1
