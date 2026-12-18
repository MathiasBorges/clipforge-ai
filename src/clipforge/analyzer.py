"""Multimodal video analyzer using Gemini Interactions API + deterministic offline fallback."""

from __future__ import annotations

import json
import mimetypes
import os
import time
from pathlib import Path
from typing import Any

from clipforge.logging_utils import get_logger, log_event
from clipforge.schemas import ClipCandidate, ClipPlan, WordToken
from clipforge.timestamps import format_timestamp_hms

logger = get_logger("clipforge.analyzer")

DEFAULT_MODEL = "gemini-4-hydrogen"
DEFAULT_FALLBACK_MODEL = "gemini-3.5-flash-lite"

SYSTEM_PROMPT = """Você é um editor-chefe especialista em vídeos curtos verticais (Reels, TikTok e YouTube Shorts) para conteúdos gerais (podcasts, aulas, palestras, entrevistas, tutoriais e vlogs).

REGRAS OBRIGATÓRIAS:
1. Cada corte DEVE ter entre 15 e 60 segundos (ideal: 25s a 50s).
2. Gancho forte nos 3 primeiros segundos: comece em uma frase de impacto, pergunta direta ou demonstração clara.
3. Sentido completo: o corte precisa começar no início lógico de um raciocínio e fechar em uma conclusão clara.
4. FIDELIDADE AO CONTEÚDO: nunca invente falas, opiniões ou fatos que não estejam no vídeo.
5. Verifique os timestamps reais para que start_time e end_time correspondam exatamente ao trecho escolhido.
6. Retorne JSON estritamente conforme o schema solicitado.
"""


def build_offline_clip_plan(
    words: list[WordToken],
    *,
    video_duration_sec: float,
    max_cuts: int = 3,
    target_duration_sec: float = 30.0,
) -> ClipPlan:
    """Deterministic fallback that segments high-speech-density windows when GEMINI_API_KEY is absent."""
    if not words or video_duration_sec < 15:
        return ClipPlan(source_summary="Sem fala suficiente para gerar cortes automáticos.", clips=[])

    window = min(target_duration_sec, max(15.0, video_duration_sec))
    step = max(10.0, window * 0.75)
    windows: list[tuple[int, float, float, str]] = []

    cursor = 0.0
    while cursor + 15.0 <= video_duration_sec:
        end = min(video_duration_sec, cursor + window)
        segment_words = [w.word for w in words if cursor <= w.start <= end]
        if len(segment_words) >= 8:
            text_preview = " ".join(segment_words[:18])
            windows.append((len(segment_words), cursor, end, text_preview))
        cursor += step

    windows.sort(key=lambda item: (-item[0], item[1]))
    chosen: list[ClipCandidate] = []
    for idx, (_count, start, end, preview) in enumerate(windows[:max_cuts], start=1):
        headline = " ".join(preview.split()[:6])[:48]
        chosen.append(
            ClipCandidate(
                clip_id=f"clip_{idx:02d}",
                start_time=format_timestamp_hms(start).split(".")[0],
                end_time=format_timestamp_hms(end).split(".")[0],
                category="highlight",
                hook_reason="Segmento selecionado deterministicamente por alta densidade de fala contínua.",
                headline=headline or f"Destaque #{idx}",
                title=f"Destaque #{idx}: {headline}"[:100],
                caption=f"Trecho selecionado automaticamente: \"{preview}...\"",
                tags=["shorts", "reels", "destaque"],
            )
        )

    return ClipPlan(
        source_summary=f"Plano gerado em modo determinístico offline ({len(chosen)} trechos candidatos).",
        clips=chosen,
    )


def analyze_video_with_gemini(
    *,
    youtube_url: str | None = None,
    local_file: Path | None = None,
    max_cuts: int = 3,
    min_duration_sec: int = 15,
    max_duration_sec: int = 60,
    language: str = "pt",
    api_key: str | None = None,
    model: str | None = None,
    fallback_model: str | None = None,
    genai_client: Any | None = None,
) -> tuple[ClipPlan, str]:
    """Analyze a YouTube URL or local video via Gemini Interactions API with structured output."""
    if bool(youtube_url) == bool(local_file):
        raise ValueError("Informe exatamente um entre youtube_url ou local_file.")

    resolved_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
    if not resolved_key and genai_client is None:
        raise RuntimeError("GEMINI_API_KEY não configurada. Use modo offline com transcrição ou configure .env.")

    client = genai_client
    if client is None:
        from google import genai

        client = genai.Client(api_key=resolved_key)

    uploaded_name: str | None = None
    if youtube_url:
        video_block: dict[str, Any] = {"type": "video", "uri": youtube_url}
    else:
        assert local_file is not None
        mime_type, _ = mimetypes.guess_type(str(local_file))
        mime_type = mime_type or "video/mp4"
        uploaded = client.files.upload(file=str(local_file), config={"mime_type": mime_type})
        uploaded_name = uploaded.name
        while not uploaded.state or uploaded.state.name != "ACTIVE":
            if uploaded.state and uploaded.state.name == "FAILED":
                raise RuntimeError(f"Falha ao processar vídeo na Gemini File API: {uploaded.name}")
            time.sleep(2)
            uploaded = client.files.get(name=uploaded.name)
        video_block = {"type": "video", "uri": uploaded.uri, "mime_type": uploaded.mime_type or mime_type}

    user_prompt = (
        f"Selecione até {max_cuts} melhores trechos deste vídeo para cortes verticais 9:16 "
        f"(entre {min_duration_sec}s e {max_duration_sec}s cada). Idioma principal de saída: {language}."
    )
    primary = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    secondary = fallback_model or os.getenv("GEMINI_FALLBACK_MODEL", DEFAULT_FALLBACK_MODEL)
    models = [primary] + ([secondary] if secondary and secondary != primary else [])

    last_err: Exception | None = None
    try:
        for candidate_model in models:
            try:
                interaction = client.interactions.create(
                    model=candidate_model,
                    system_instruction=SYSTEM_PROMPT,
                    input=[video_block, {"type": "text", "text": user_prompt}],
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": ClipPlan.model_json_schema(),
                    },
                    store=False,
                )
                raw_text = getattr(interaction, "output_text", None) or ""
                plan = ClipPlan.model_validate(json.loads(raw_text))
                log_event(logger, "video_analyzed", model=candidate_model, cuts_proposed=len(plan.clips))
                return plan, candidate_model
            except Exception as exc:
                last_err = exc
                log_event(logger, "gemini_model_failed", level=30, model=candidate_model, error=str(exc))
        raise RuntimeError(f"Todos os modelos Gemini falharam: {last_err}")
    finally:
        if uploaded_name and hasattr(client, "files"):
            try:
                client.files.delete(name=uploaded_name)
            except Exception:
                pass
