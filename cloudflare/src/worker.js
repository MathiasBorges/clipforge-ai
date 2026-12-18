/**
 * ClipForge AI — Cloudflare Worker (Live Guardrail Validator & Storyboard API)
 */

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}

function parseTimestamp(val) {
  if (typeof val === "number") {
    if (!Number.isFinite(val) || val < 0) throw new Error(`Timestamp inválido: ${val}`);
    return val;
  }
  const raw = String(val || "").trim();
  if (!raw) throw new Error("Timestamp vazio");
  if (/^\d+(?:\.\d+)?$/.test(raw)) return Number(raw);
  const m = raw.match(/^(?:(\d{1,2}):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$/);
  if (!m) throw new Error(`Formato inválido: ${raw}`);
  const h = Number(m[1] || 0);
  const min = Number(m[2]);
  const sec = Number(m[3]);
  if (min >= 60 || sec >= 60) throw new Error(`Minutos/segundos fora do intervalo: ${raw}`);
  return h * 3600 + min * 60 + sec;
}

function formatHms(seconds) {
  const ms = Math.round(Math.max(0, seconds) * 1000);
  const h = Math.floor(ms / 3600000);
  const m = Math.floor((ms % 3600000) / 60000);
  const s = Math.floor((ms % 60000) / 1000);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function overlapRatio(aStart, aEnd, bStart, bEnd) {
  const inter = Math.max(0, Math.min(aEnd, bEnd) - Math.max(aStart, bStart));
  if (inter <= 0) return 0;
  const shorter = Math.max(0.001, Math.min(aEnd - aStart, bEnd - bStart));
  return inter / shorter;
}

function validatePlan(body) {
  const videoDuration = Number(body?.video_duration_sec || 0);
  const minDur = Number(body?.min_duration_sec ?? 15);
  const maxDur = Number(body?.max_duration_sec ?? 60);
  const maxOverlap = Number(body?.max_overlap_ratio ?? 0.35);
  const cropMode = String(body?.crop_mode || "smart_upper");
  const clips = Array.isArray(body?.clips) ? body.clips : [];

  if (!Number.isFinite(videoDuration) || videoDuration <= 0) {
    throw new Error("video_duration_sec deve ser um número positivo.");
  }

  const accepted = [];
  const rejected = [];

  for (const cand of clips) {
    const clipId = String(cand?.clip_id || `clip_${accepted.length + rejected.length + 1}`);
    const adjustments = [];
    let start;
    let end;
    try {
      start = parseTimestamp(cand?.start_time);
      end = parseTimestamp(cand?.end_time);
    } catch (e) {
      rejected.push({ clip_id: clipId, reason: `timestamp_invalido: ${e.message}` });
      continue;
    }

    if (start >= videoDuration) {
      rejected.push({ clip_id: clipId, reason: `inicio_fora_do_video (${start.toFixed(1)}s >= ${videoDuration.toFixed(1)}s)` });
      continue;
    }
    if (end > videoDuration) {
      adjustments.push(`end_sec ajustado de ${end.toFixed(1)}s para ${videoDuration.toFixed(1)}s`);
      end = videoDuration;
    }
    if (end <= start) {
      rejected.push({ clip_id: clipId, reason: "intervalo_inverso_ou_vazio" });
      continue;
    }

    let duration = end - start;
    if (duration > maxDur) {
      end = Number((start + maxDur).toFixed(2));
      adjustments.push(`duração ${duration.toFixed(1)}s limitada ao teto de ${maxDur}s`);
      duration = end - start;
    }
    if (duration < minDur) {
      rejected.push({ clip_id: clipId, reason: `duracao_abaixo_do_minimo (${duration.toFixed(1)}s < ${minDur}s)` });
      continue;
    }

    const overlaps = accepted.filter((ex) => overlapRatio(start, end, ex.start_sec, ex.end_sec) > maxOverlap);
    if (overlaps.length > 0) {
      rejected.push({ clip_id: clipId, reason: `sobreposicao_excessiva_com: ${overlaps.map((o) => o.clip_id).join(",")}` });
      continue;
    }

    let headline = String(cand?.headline || "Destaque").trim();
    if (headline.length > 48) {
      headline = `${headline.slice(0, 47).trimEnd()}…`;
      adjustments.push("headline truncada para 48 chars");
    }

    const vf =
      cropMode === "letterbox"
        ? "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,fps=30"
        : cropMode === "center"
          ? "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30"
          : "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920:(iw-1080)/2:(ih-1920)*0.25,fps=30";

    const ffmpegCmd = `ffmpeg -y -ss ${formatHms(start)} -to ${formatHms(end)} -i input.mp4 -vf "${vf},ass='${clipId}.ass'" -c:v libx264 -crf 20 -c:a aac output/${clipId}.mp4`;

    accepted.push({
      clip_id: clipId,
      start_sec: Number(start.toFixed(2)),
      end_sec: Number(end.toFixed(2)),
      duration_sec: Number(duration.toFixed(2)),
      category: String(cand?.category || "highlight"),
      headline,
      title: String(cand?.title || headline).slice(0, 100),
      hook_reason: String(cand?.hook_reason || ""),
      caption: String(cand?.caption || ""),
      adjustments,
      ffmpeg_command: ffmpegCmd,
    });
  }

  return { video_duration_sec: videoDuration, accepted, rejected };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/health") {
      return jsonResponse({ status: "ok", service: "clipforge-ai-studio", timestamp: new Date().toISOString() });
    }
    if (url.pathname === "/api/validate-plan" && request.method === "POST") {
      try {
        const body = await request.json();
        return jsonResponse(validatePlan(body));
      } catch (err) {
        return jsonResponse({ error: String(err?.message || err) }, 400);
      }
    }
    if (env.ASSETS) return env.ASSETS.fetch(request);
    return new Response("Not Found", { status: 404 });
  },
};
