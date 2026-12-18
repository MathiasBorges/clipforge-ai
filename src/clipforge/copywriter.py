"""Generic, configurable publish pack generator for YouTube Shorts, TikTok, and Reels."""

from __future__ import annotations

from typing import Any

from clipforge.schemas import ValidatedClip
from clipforge.timestamps import format_timestamp_hms


def build_publish_pack(clip: ValidatedClip, brand_cfg: dict[str, Any] | None = None) -> str:
    """Render ready-to-paste copy without any hardcoded creator or affiliate links."""
    brand = brand_cfg or {}
    channel = str(brand.get("channel_name") or "Seu Canal").strip()
    cta = str(brand.get("default_cta") or "Inscreva-se para acompanhar os próximos conteúdos.").strip()
    base_tags = [str(t).strip() for t in (brand.get("default_hashtags") or ["#shorts", "#reels"]) if str(t).strip()]

    clip_hashtags = [t if t.startswith("#") else f"#{t.replace(' ', '')}" for t in clip.tags]
    merged_tags = list(dict.fromkeys([*clip_hashtags, *base_tags]))[:8]
    tags_line = " ".join(merged_tags)

    start_hms = format_timestamp_hms(clip.start_sec).split(".")[0]
    end_hms = format_timestamp_hms(clip.end_sec).split(".")[0]

    return (
        f"# Publish Pack — {clip.clip_id} ({clip.category})\n\n"
        f"- **Canal:** {channel}\n"
        f"- **Intervalo original:** `{start_hms}` → `{end_hms}` ({clip.duration_sec:.1f}s)\n"
        f"- **Headline no vídeo:** {clip.headline}\n"
        f"- **Motivo de retenção:** {clip.hook_reason}\n\n"
        "---\n\n"
        "## YouTube Shorts\n"
        f"**Título:** `{clip.title}`\n\n"
        "**Descrição:**\n"
        f"{clip.caption}\n\n{cta}\n\n{tags_line}\n\n"
        "## Instagram Reels & TikTok\n"
        f"{clip.caption}\n\n{cta}\n\n{tags_line}\n"
    )
