const SAMPLES = {
  podcast: {
    duration: 900,
    clips: [
      {
        clip_id: "clip_01",
        start_time: "01:12",
        end_time: "01:48",
        category: "insight",
        headline: "Por que agentes precisam de travas",
        title: "Por que agentes de IA precisam de travas determinísticas",
        hook_reason: "Abre com pergunta direta sobre falhas silenciosas em produção.",
        caption: "Sem validação determinística, um LLM pode gerar argumentos fora de contrato.",
      },
      {
        clip_id: "clip_02",
        start_time: "06:30",
        end_time: "07:15",
        category: "debate",
        headline: "Busca híbrida BM25 + embeddings",
        title: "Quando combinar BM25 com busca vetorial via RRF",
        hook_reason: "Mostra caso real em que busca puramente semântica erra códigos exatos.",
        caption: "Combinar BM25 com RRF aumenta drasticamente a precisão em termos técnicos.",
      },
    ],
  },
  tutorial: {
    duration: 600,
    clips: [
      {
        clip_id: "clip_01",
        start_time: "00:45",
        end_time: "01:25",
        category: "tutorial",
        headline: "Validação estrita com Pydantic v2",
        title: "Garantindo JSON válido na saída de LLMs com Pydantic v2",
        hook_reason: "Demonstração direta de schema JSON em 40 segundos.",
        caption: "Valide contratos de entrada e saída antes de persistir no banco SQL.",
      },
    ],
  },
  broken: {
    duration: 180,
    clips: [
      {
        clip_id: "clip_ok",
        start_time: "00:10",
        end_time: "00:45",
        category: "highlight",
        headline: "Corte válido dentro dos limites",
        title: "Trecho válido de 35 segundos",
        hook_reason: "Intervalo regular.",
        caption: "Corte aprovado sem ajustes.",
      },
      {
        clip_id: "clip_too_short",
        start_time: "01:00",
        end_time: "01:06",
        category: "highlight",
        headline: "Curto demais",
        title: "Vai ser rejeitado por ter menos de 15s",
        hook_reason: "Teste guardrail.",
        caption: "Deve falhar na validação de duração mínima.",
      },
      {
        clip_id: "clip_overlap",
        start_time: "00:15",
        end_time: "00:50",
        category: "highlight",
        headline: "Corte duplicado",
        title: "Sobrepõe quase todo o clip_ok",
        hook_reason: "Teste de sobreposição.",
        caption: "Deve ser rejeitado por overlap > 35%.",
      },
      {
        clip_id: "clip_long_clamped",
        start_time: "01:20",
        end_time: "02:55",
        category: "tutorial",
        headline: "Este corte ultrapassa 60 segundos e tem uma headline bem maior que quarenta e oito caracteres",
        title: "Corte ajustado automaticamente ao teto de 60s",
        hook_reason: "Teste de clamp automático.",
        caption: "Ajustado deterministicamente para 60s.",
      },
    ],
  },
};

const planInput = document.getElementById("planInput");
const videoDuration = document.getElementById("videoDuration");
const cropMode = document.getElementById("cropMode");
const validateBtn = document.getElementById("validateBtn");
const errBox = document.getElementById("errBox");
const outputList = document.getElementById("outputList");
const timelineTrack = document.getElementById("timelineTrack");
const summaryCounts = document.getElementById("summaryCounts");

function esc(v) {
  return String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function loadSample(name) {
  const s = SAMPLES[name];
  if (!s) return;
  videoDuration.value = String(s.duration);
  planInput.value = JSON.stringify(s.clips, null, 2);
  runValidation();
}

function selectClipPreview(clip) {
  document.getElementById("previewBadge").textContent = `${clip.category.toUpperCase()} · 9:16`;
  document.getElementById("previewHeadline").textContent = clip.headline;
  document.getElementById("previewTime").textContent = `${clip.start_sec}s → ${clip.end_sec}s (${clip.duration_sec}s)`;
}

async function runValidation() {
  errBox.classList.add("hidden");
  let clips;
  try {
    clips = JSON.parse(planInput.value);
  } catch (e) {
    errBox.textContent = `JSON inválido no editor: ${e.message}`;
    errBox.classList.remove("hidden");
    return;
  }

  try {
    const res = await fetch("/api/validate-plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        video_duration_sec: Number(videoDuration.value),
        crop_mode: cropMode.value,
        clips,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);

    summaryCounts.innerHTML = `
      <span class="badge-ok">Aceitos: ${data.accepted.length}</span>
      <span class="badge-err">Rejeitados: ${data.rejected.length}</span>
    `;

    timelineTrack.innerHTML = data.accepted
      .map((c) => {
        const left = (c.start_sec / data.video_duration_sec) * 100;
        const width = Math.max(2, (c.duration_sec / data.video_duration_sec) * 100);
        return `<div class="timeline-seg" style="left:${left.toFixed(2)}%;width:${width.toFixed(2)}%" title="${esc(c.clip_id)}: ${c.start_sec}s-${c.end_sec}s"></div>`;
      })
      .join("");

    if (data.accepted.length > 0) selectClipPreview(data.accepted[0]);

    const acceptedHtml = data.accepted
      .map(
        (c, idx) => `
          <article class="clip-card" data-idx="${idx}">
            <h3>✓ ${esc(c.clip_id)} — ${esc(c.headline)}</h3>
            <div class="clip-meta">${c.start_sec}s → ${c.end_sec}s (${c.duration_sec}s) · ${esc(c.category)}</div>
            <div class="cmd-box">${esc(c.ffmpeg_command)}</div>
            ${c.adjustments.length ? `<div class="adj-note">Ajuste guardrail: ${esc(c.adjustments.join(" | "))}</div>` : ""}
          </article>
        `
      )
      .join("");

    const rejectedHtml = data.rejected
      .map(
        (r) => `
          <article class="clip-card rejected">
            <h3>✕ ${esc(r.clip_id)} — Rejeitado pelo guardrail</h3>
            <div class="clip-meta">Motivo: ${esc(r.reason)}</div>
          </article>
        `
      )
      .join("");

    outputList.innerHTML = acceptedHtml + rejectedHtml;
    outputList.querySelectorAll(".clip-card[data-idx]").forEach((el) => {
      el.addEventListener("click", () => {
        const clip = data.accepted[Number(el.dataset.idx)];
        if (clip) selectClipPreview(clip);
      });
    });
  } catch (e) {
    errBox.textContent = `Erro na validação: ${e.message}`;
    errBox.classList.remove("hidden");
  }
}

document.querySelectorAll(".pill-btn").forEach((b) => {
  b.addEventListener("click", () => loadSample(b.dataset.sample));
});
validateBtn.addEventListener("click", runValidation);

loadSample("broken");
