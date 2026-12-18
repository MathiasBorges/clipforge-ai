# ClipForge AI — Pipeline Geral de Cortes Verticais (9:16) com Gemini API, Whisper, FFmpeg e Guardrails

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FFmpeg](https://img.shields.io/badge/Video-FFmpeg-007808?logo=ffmpeg&logoColor=white)
![Gemini Interactions API](https://img.shields.io/badge/AI-Gemini%204%20Hydrogen-4285F4?logo=google&logoColor=white)
![Cloudflare Workers](https://img.shields.io/badge/Demo-Cloudflare%20Workers-F38020?logo=cloudflare&logoColor=white)
![CI](https://github.com/MathiasBorges/clipforge-ai/actions/workflows/ci.yml/badge.svg)

> **Validador de Guardrails & Storyboard 9:16 ao vivo (Cloudflare Workers):** [https://clipforge-ai.mathiasbm377.workers.dev](https://clipforge-ai.mathiasbm377.workers.dev)

---

## 1. O que é este projeto?

O **ClipForge AI** é uma automação modular e **100% agnóstica de nicho** em Python para transformar vídeos longos (podcasts, aulas, entrevistas, palestras, tutoriais, transmissões gravadas ou arquivos `.mp4`/`.mkv` locais) em **cortes verticais `9:16` (`1080x1920`) prontos para YouTube Shorts, Instagram Reels e TikTok**.

Todo o fluxo é orientado por contratos **Pydantic v2** e **travas determinísticas**:
1. **Análise Multimodal (`analyzer.py`):** envia uma URL pública do YouTube ou um vídeo local (via Gemini Files API) para a **Gemini Interactions API** (`gemini-4-hydrogen`, com fallback para `gemini-3.5-flash-lite`) solicitando saída JSON estrita (`ClipPlan`) — ou opera em **modo determinístico offline** baseado em densidade de fala quando não há chave de API.
2. **Guardrails Determinísticos (`guardrails.py`):** antes de acionar o FFmpeg, audita todos os cortes propostos pela IA: rejeita timestamps inválidos ou fora da duração real do vídeo, aplica teto de duração (`15s–60s`), remove cortes sobrepostos acima de `35%` de interseção e limita títulos/headlines aos tetos das plataformas.
3. **Transcrição & Legendas Karaokê (`transcriber.py` + `subtitles.py`):** suporta transcrição palavra-a-palavra (Groq `whisper-large-v3-turbo`, Gemini ou local), normaliza tokens quebrados (ex.: `R` + `$100` → `R$100`) e gera legendas `.ass` com destaque ativo palavra por palavra.
4. **Renderização Segura 9:16 (`renderer.py`) & Publish Pack (`copywriter.py`):** monta comandos FFmpeg em lista `argv` (zero `shell=True`), com modos de enquadramento (`smart_upper`, `center`, `letterbox`), gera pacote de texto/hashtags personalizável via `config.yaml` e registra cada execução no **SQLite**.

---

## 2. Qual problema ele resolve?

- **Edição manual repetitiva:** assistir horas de vídeo para marcar timestamps, recortar para 9:16, legendar palavra por palavra e redigir títulos/descrições consome horas por episódio.
- **Falhas silenciosas de LLMs em vídeo:** modelos multimodais frequentemente propõem timestamps maiores que o vídeo, cortes curtos demais (`< 15s`), longos demais (`> 60s`) ou duplicados no mesmo trecho. A camada `guardrails.py` intercepta e corrige/rejeita esses erros antes da renderização.
- **Acoplamento a um único canal:** todas as preferências (nome do canal, CTA, hashtags, resolução, margens, limites de duração e modelo de IA) ficam desacopladas em `config.yaml`, servindo para qualquer criador, educador ou equipe de conteúdo.

---

## 3. Arquitetura do Sistema

```mermaid
flowchart TD
    IN[Vídeo Local .mp4/.mkv ou URL YouTube] --> AN{Modo de Análise}
    AN -->|Com GEMINI_API_KEY| GEM[Gemini Interactions API<br/>gemini-4-hydrogen / 3.5-flash-lite<br/>JSON Schema ClipPlan]
    AN -->|Offline / Fallback| OFF[Segmentador Determinístico<br/>por Densidade de Fala]
    GEM --> GR[Guardrails Determinísticos<br/>Duração 15-60s · Bounds · Anti-Overlap]
    OFF --> GR
    GR -->|Rejeitados| AUD[Relatório de Auditoria<br/>Motivos registrados]
    GR -->|Aceitos| ASR[Transcrição Palavra-a-Palavra<br/>Groq Whisper / Gemini / Local]
    ASR --> SUB[Gerador de Legendas .ASS<br/>Estilo Karaokê 9:16]
    SUB --> FF[FFmpeg Renderer<br/>smart_upper / center / letterbox<br/>1080x1920 H.264/AAC]
    FF --> OUT[Cortes .mp4 + publish_pack.md]
    FF --> DB[(SQLite<br/>video_jobs & clips)]
    FF --> LOG[Logs Estruturados JSON]
```

---

## 4. Stack Tecnológica

| Camada | Tecnologias |
| :--- | :--- |
| **Linguagem & Contratos** | Python 3.11+, Pydantic v2, PyYAML, `python-dotenv` |
| **Análise Multimodal & ASR** | Google Gemini Interactions API (`google-genai` >= 3.8), Groq Whisper API (`httpx`), suporte opcional a `faster-whisper` |
| **Processamento de Vídeo** | FFmpeg / FFprobe (enquadramento 9:16, H.264/AAC, legendas ASS) |
| **Persistência & Observabilidade** | SQLite (`video_jobs`, `clips`), logs estruturados em JSON |
| **Testes, CI & Container** | `pytest` (unitários + evals de guardrails), Docker (com FFmpeg), GitHub Actions |
| **Demo Web Interativa** | Cloudflare Workers + Static Assets (validador ao vivo de planos JSON e preview 9:16) |

---

## 5. Estrutura de Pastas

```text
clipforge-ai/
├── .github/workflows/ci.yml              # CI executando pytest em cada push/PR
├── cloudflare/                           # Studio interativo na Cloudflare Workers
│   ├── public/                           # UI de edição JSON, timeline e preview 9:16
│   ├── src/worker.js                     # Endpoint /api/validate-plan + geração FFmpeg
│   └── wrangler.jsonc
├── src/clipforge/
│   ├── schemas.py                        # Contratos Pydantic v2 (ClipPlan, ValidatedClip, WordToken)
│   ├── timestamps.py                     # Conversão MM:SS / HH:MM:SS / ASS
│   ├── guardrails.py                     # Travas determinísticas (bounds, duração, anti-overlap, limites de texto)
│   ├── analyzer.py                       # Gemini Interactions API + fallback determinístico offline
│   ├── transcriber.py                    # Normalização de tokens e integração Groq Whisper
│   ├── subtitles.py                      # Geração de legendas karaokê .ass
│   ├── renderer.py                       # FFprobe + construtor seguro de comandos FFmpeg
│   ├── copywriter.py                     # Gerador configurável de Publish Pack (Shorts/Reels/TikTok)
│   ├── storage.py                        # Catálogo SQLite de jobs e cortes
│   ├── logging_utils.py                  # Logs estruturados em JSON
│   └── cli.py                            # CLI (analyze, validate, render, history)
├── tests/
│   ├── test_guardrails_evals.py          # Evals determinísticos de regressão dos guardrails
│   ├── test_subtitles_and_transcribe.py  # Testes de timestamps, normalização e ASS
│   └── test_renderer_and_analyzer.py     # Testes de FFmpeg, copywriter, Gemini mock e SQLite
├── config.yaml                           # Configuração genérica do canal, IA e vídeo
├── Dockerfile                            # Imagem Python 3.12 + FFmpeg pronta para produção
├── pyproject.toml
├── requirements.txt
└── .env.example
```

---

## 6. Como Executar Localmente (Passo a Passo)

### Pré-requisitos
- **Python 3.11+**
- **FFmpeg / FFprobe** instalado no `PATH` (necessário apenas para o comando `render`; `analyze`, `validate` e toda a suíte `pytest` funcionam sem renderizar vídeo)
- **Docker** *(opcional — já traz FFmpeg pré-instalado)*

### 6.1 Clonagem e Ambiente Virtual

**Windows (PowerShell):**
```powershell
git clone https://github.com/MathiasBorges/clipforge-ai.git
cd clipforge-ai
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e . --no-deps
Copy-Item .env.example .env
```

**Linux / macOS (Bash/Zsh):**
```bash
git clone https://github.com/MathiasBorges/clipforge-ai.git
cd clipforge-ai
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-deps
cp .env.example .env
```

### 6.2 Configurar `.env` e `config.yaml`
1. Preencha `GEMINI_API_KEY` no `.env` para usar a análise multimodal via Gemini (e `GROQ_API_KEY` caso queira transcrição em nuvem).
2. Ajuste nome do canal, CTA, hashtags e `crop_mode` (`smart_upper`, `center` ou `letterbox`) em `config.yaml`.

### 6.3 Comandos da CLI
```bash
# 1. Analisar um vídeo público do YouTube ou arquivo local e salvar plan.json
clipforge analyze --video ./meu_podcast.mp4 --max-cuts 4 --out output/plan.json

# 2. Auditar/validar o plano com os guardrails determinísticos (sem renderizar)
clipforge validate output/plan.json --duration 900

# 3. Renderizar cortes 9:16 (.mp4) + Publish Packs (.md) e registrar no SQLite
clipforge render --video ./meu_podcast.mp4 --plan output/plan.json --out-dir output/clips

# 4. Consultar histórico de execuções salvo no SQLite
clipforge history --limit 10
```

### 6.4 Executar via Docker (já inclui FFmpeg)
```bash
docker build -t clipforge-ai .
docker run --rm --env-file .env -v "${PWD}/output:/app/output" clipforge-ai validate /app/output/plan.json --duration 900
```

---

## 7. Como Rodar os Testes e Evals de Regressão

Toda a suíte roda **100% offline** sem chave de API e sem arquivos de vídeo pesados:

```bash
pytest -v
```

Saída esperada:
```text
tests/test_guardrails_evals.py::test_eval_guardrails_reject_out_of_bounds_short_and_overlapping_clips PASSED
tests/test_guardrails_evals.py::test_eval_guardrails_clamp_overlong_clip_and_long_headline PASSED
tests/test_renderer_and_analyzer.py::test_ffmpeg_command_builder_uses_safe_argv_and_crop_modes PASSED
tests/test_renderer_and_analyzer.py::test_publish_pack_is_generic_and_configurable PASSED
tests/test_renderer_and_analyzer.py::test_mocked_gemini_analyzer_offline_fallback_and_sqlite_storage PASSED
tests/test_subtitles_and_transcribe.py::test_timestamp_parsing_and_formatting PASSED
tests/test_subtitles_and_transcribe.py::test_normalize_word_tokens_merges_currency_and_punctuation PASSED
tests/test_subtitles_and_transcribe.py::test_build_ass_subtitles_generates_word_highlight_events PASSED
```

---

## 8. Exemplos Práticos de Entrada e Saída

### Exemplo de Payload `POST /api/validate-plan` (Cloudflare Worker)
```json
{
  "video_duration_sec": 180,
  "crop_mode": "smart_upper",
  "clips": [
    {
      "clip_id": "clip_01",
      "start_time": "00:10",
      "end_time": "00:45",
      "category": "tutorial",
      "headline": "Validação estrita com Pydantic v2",
      "title": "Como validar JSON de LLMs com Pydantic v2"
    },
    {
      "clip_id": "clip_overlap",
      "start_time": "00:15",
      "end_time": "00:50",
      "category": "highlight",
      "headline": "Trecho duplicado"
    }
  ]
}
```

### Exemplo de Log Estruturado em JSON
```json
{"timestamp":"2026-12-18T15:35:10.420105+00:00","level":"INFO","logger":"clipforge.analyzer","message":"video_analyzed","event":"video_analyzed","model":"gemini-4-hydrogen","cuts_proposed":4}
```

---

## 9. Segurança e Dados

- Este repositório foi construído do zero com **arquitetura genérica e dados 100% sintéticos**.
- Não contém vídeos de terceiros, links de afiliado, credenciais, arquivos `.env` reais ou caminhos absolutos de máquina local.
- Todos os comandos FFmpeg são montados exclusivamente via lista `argv` (`subprocess.run([...])`, sem `shell=True`), prevenindo injeção de comandos.
