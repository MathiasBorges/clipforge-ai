"""Deterministic guardrails validating AI-selected video timestamps, duration, overlap, and text limits."""

from __future__ import annotations

from clipforge.schemas import ClipPlan, RejectedClip, ValidatedClip, ValidationReport
from clipforge.timestamps import parse_timestamp


def compute_overlap_ratio(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    """Return overlap fraction relative to the shorter clip duration."""
    inter = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    if inter <= 0.0:
        return 0.0
    shorter = max(0.001, min(a_end - a_start, b_end - b_start))
    return inter / shorter


def validate_clip_plan(
    plan: ClipPlan,
    *,
    video_duration_sec: float,
    min_duration_sec: float = 15.0,
    max_duration_sec: float = 60.0,
    max_overlap_ratio: float = 0.35,
    max_headline_chars: int = 48,
    max_title_chars: int = 100,
) -> ValidationReport:
    """Apply deterministic checks so invalid, out-of-bounds, or duplicated AI clips never reach FFmpeg."""
    if video_duration_sec <= 0:
        raise ValueError("video_duration_sec deve ser positivo.")

    accepted: list[ValidatedClip] = []
    rejected: list[RejectedClip] = []

    for cand in plan.clips:
        adjustments: list[str] = []
        try:
            start = parse_timestamp(cand.start_time)
            end = parse_timestamp(cand.end_time)
        except ValueError as exc:
            rejected.append(RejectedClip(clip_id=cand.clip_id, reason=f"timestamp_invalido: {exc}"))
            continue

        if start >= video_duration_sec:
            rejected.append(
                RejectedClip(
                    clip_id=cand.clip_id,
                    reason=f"inicio_fora_do_video: {start:.1f}s >= {video_duration_sec:.1f}s",
                )
            )
            continue

        if end > video_duration_sec:
            adjustments.append(f"end_sec ajustado de {end:.1f}s para fim do vídeo ({video_duration_sec:.1f}s)")
            end = video_duration_sec

        if end <= start:
            rejected.append(RejectedClip(clip_id=cand.clip_id, reason="intervalo_inverso_ou_vazio"))
            continue

        duration = end - start
        if duration > max_duration_sec:
            new_end = round(start + max_duration_sec, 2)
            adjustments.append(f"duração {duration:.1f}s reduzida para teto de {max_duration_sec:.0f}s")
            end = new_end
            duration = end - start

        if duration < min_duration_sec:
            rejected.append(
                RejectedClip(
                    clip_id=cand.clip_id,
                    reason=f"duracao_abaixo_do_minimo: {duration:.1f}s < {min_duration_sec:.0f}s",
                )
            )
            continue

        overlaps = [
            existing.clip_id
            for existing in accepted
            if compute_overlap_ratio(start, end, existing.start_sec, existing.end_sec) > max_overlap_ratio
        ]
        if overlaps:
            rejected.append(
                RejectedClip(
                    clip_id=cand.clip_id,
                    reason=f"sobreposicao_excessiva_com: {','.join(overlaps)}",
                )
            )
            continue

        headline = cand.headline.strip()
        if len(headline) > max_headline_chars:
            headline = headline[: max_headline_chars - 1].rstrip() + "…"
            adjustments.append(f"headline truncada para {max_headline_chars} chars")

        title = cand.title.strip()
        if len(title) > max_title_chars:
            title = title[: max_title_chars - 1].rstrip() + "…"
            adjustments.append(f"title truncado para {max_title_chars} chars")

        clean_tags = [t.strip() for t in cand.tags if t.strip()][:8]

        accepted.append(
            ValidatedClip(
                clip_id=cand.clip_id,
                start_sec=round(start, 2),
                end_sec=round(end, 2),
                duration_sec=round(duration, 2),
                category=cand.category,
                hook_reason=cand.hook_reason.strip(),
                headline=headline,
                title=title,
                caption=cand.caption.strip(),
                tags=clean_tags,
                adjustments=adjustments,
            )
        )

    return ValidationReport(accepted=accepted, rejected=rejected)
