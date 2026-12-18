"""Deterministic regression evals for ClipForge AI timestamp, duration, and overlap guardrails."""

from __future__ import annotations

from clipforge.guardrails import validate_clip_plan
from clipforge.schemas import ClipCandidate, ClipPlan


def _cand(clip_id: str, start: str, end: str, headline: str = "Headline teste") -> ClipCandidate:
    return ClipCandidate(
        clip_id=clip_id,
        start_time=start,
        end_time=end,
        category="highlight",
        hook_reason="Gancho claro nos primeiros 3 segundos.",
        headline=headline,
        title="Título de teste para vídeo vertical",
        caption="Legenda fiel ao conteúdo do vídeo.",
        tags=["python", "ia"],
    )


def test_eval_guardrails_reject_out_of_bounds_short_and_overlapping_clips() -> None:
    plan = ClipPlan(
        source_summary="Teste de regressão de guardrails",
        clips=[
            _cand("clip_valid", "00:10", "00:45"),
            _cand("clip_short", "01:00", "01:08"),  # 8s < 15s -> reject
            _cand("clip_overlap", "00:15", "00:50"),  # >35% overlap with clip_valid -> reject
            _cand("clip_past_end", "05:00", "05:30"),  # start >= 180s -> reject
            _cand("clip_inverted", "01:40", "01:20"),  # end <= start -> reject
            _cand("clip_bad_ts", "99:99", "100:20"),  # invalid timestamp -> reject
        ],
    )

    report = validate_clip_plan(plan, video_duration_sec=180.0, min_duration_sec=15.0, max_duration_sec=60.0)
    assert [c.clip_id for c in report.accepted] == ["clip_valid"]
    rejected_map = {r.clip_id: r.reason for r in report.rejected}
    assert "duracao_abaixo_do_minimo" in rejected_map["clip_short"]
    assert "sobreposicao_excessiva" in rejected_map["clip_overlap"]
    assert "inicio_fora_do_video" in rejected_map["clip_past_end"]
    assert "intervalo_inverso" in rejected_map["clip_inverted"]
    assert "timestamp_invalido" in rejected_map["clip_bad_ts"]


def test_eval_guardrails_clamp_overlong_clip_and_long_headline() -> None:
    long_headline = "Esta headline excede deliberadamente quarenta e oito caracteres para testar truncamento"
    plan = ClipPlan(
        source_summary="Teste de clamp determinístico",
        clips=[_cand("clip_long", "00:20", "02:30", headline=long_headline)],
    )
    report = validate_clip_plan(plan, video_duration_sec=300.0, min_duration_sec=15.0, max_duration_sec=60.0)
    assert len(report.accepted) == 1
    clip = report.accepted[0]
    assert clip.duration_sec == 60.0
    assert clip.end_sec == 80.0
    assert len(clip.headline) <= 48
    assert len(clip.adjustments) == 2
