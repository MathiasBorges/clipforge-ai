"""Pydantic v2 schemas for ClipForge AI video analysis, guardrails, and rendering."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class WordToken(BaseModel):
    """Single word with precise start/end timing in seconds."""

    word: str = Field(min_length=1)
    start: float = Field(ge=0.0)
    end: float = Field(ge=0.0)


class ClipCandidate(BaseModel):
    """Candidate short-form clip proposed by Gemini multimodal analysis or fallback."""

    clip_id: str = Field(description="Identificador curto, ex.: clip_01")
    start_time: str = Field(description="Início no formato MM:SS ou HH:MM:SS")
    end_time: str = Field(description="Fim no formato MM:SS ou HH:MM:SS")
    category: Literal[
        "insight",
        "tutorial",
        "storytelling",
        "debate",
        "highlight",
        "summary",
    ] = Field(default="highlight", description="Categoria editorial geral do trecho")
    hook_reason: str = Field(description="Por que os 3 primeiros segundos prendem atenção e fecham uma ideia completa")
    headline: str = Field(description="Título curto para o topo do vídeo vertical (até 48 caracteres)")
    title: str = Field(description="Título para Shorts/Reels/TikTok (até 100 caracteres)")
    caption: str = Field(description="Legenda descritiva fiel ao conteúdo real do trecho")
    tags: list[str] = Field(default_factory=list, description="Tags temáticas relevantes sem spam")


class ClipPlan(BaseModel):
    """Structured output contract returned by the multimodal video analyzer."""

    source_summary: str = Field(description="Resumo objetivo do vídeo analisado")
    language: str = Field(default="pt")
    clips: list[ClipCandidate] = Field(default_factory=list)


class ValidatedClip(BaseModel):
    """Clip validated and normalized by deterministic guardrails."""

    clip_id: str
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(gt=0.0)
    duration_sec: float = Field(gt=0.0)
    category: str
    hook_reason: str
    headline: str
    title: str
    caption: str
    tags: list[str] = Field(default_factory=list)
    adjustments: list[str] = Field(default_factory=list)


class RejectedClip(BaseModel):
    """Audit record explaining why a proposed clip was rejected by guardrails."""

    clip_id: str
    reason: str


class ValidationReport(BaseModel):
    """Deterministic validation result over an AI-generated ClipPlan."""

    accepted: list[ValidatedClip] = Field(default_factory=list)
    rejected: list[RejectedClip] = Field(default_factory=list)


class VideoMetadata(BaseModel):
    """Video stream metadata returned by ffprobe."""

    width: int = Field(gt=0)
    height: int = Field(gt=0)
    duration_sec: float = Field(gt=0.0)
    has_audio: bool = True
