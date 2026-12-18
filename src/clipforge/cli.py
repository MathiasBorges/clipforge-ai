"""CLI entrypoint for ClipForge AI."""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from clipforge.analyzer import analyze_video_with_gemini
from clipforge.copywriter import build_publish_pack
from clipforge.guardrails import validate_clip_plan
from clipforge.logging_utils import get_logger, log_event
from clipforge.renderer import probe_video, render_clip
from clipforge.schemas import ClipPlan
from clipforge.storage import ClipForgeStorage

logger = get_logger("clipforge.cli")


def load_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="clipforge", description="Automação geral de cortes verticais 9:16 com IA.")
    parser.add_argument("--config", default="config.yaml", help="Caminho para config.yaml")
    sub = parser.add_subparsers(dest="command", required=True)

    an = sub.add_parser("analyze", help="Analisar vídeo (YouTube ou local) via Gemini Interactions API")
    an.add_argument("--youtube", help="URL pública de vídeo do YouTube")
    an.add_argument("--video", help="Caminho para arquivo de vídeo local")
    an.add_argument("--max-cuts", type=int, default=3)
    an.add_argument("--out", default="output/plan.json")

    val = sub.add_parser("validate", help="Aplicar guardrails determinísticos sobre um plan.json")
    val.add_argument("plan_json", help="Arquivo JSON no contrato ClipPlan")
    val.add_argument("--duration", type=float, required=True, help="Duração total do vídeo em segundos")

    ren = sub.add_parser("render", help="Renderizar cortes 9:16 a partir de vídeo local + plan.json")
    ren.add_argument("--video", required=True, help="Vídeo local de origem (.mp4/.mkv)")
    ren.add_argument("--plan", required=True, help="Arquivo plan.json validável")
    ren.add_argument("--out-dir", default="output/clips")
    ren.add_argument("--db", default="./data/clipforge.db")

    hist = sub.add_parser("history", help="Listar histórico de execuções salvo no SQLite")
    hist.add_argument("--db", default="./data/clipforge.db")
    hist.add_argument("--limit", type=int, default=10)

    args = parser.parse_args(argv)
    cfg = load_config(Path(args.config))
    v_cfg = cfg.get("video", {})

    if args.command == "analyze":
        plan, model_used = analyze_video_with_gemini(
            youtube_url=args.youtube,
            local_file=Path(args.video) if args.video else None,
            max_cuts=args.max_cuts,
            min_duration_sec=int(v_cfg.get("min_duration_sec", 15)),
            max_duration_sec=int(v_cfg.get("max_duration_sec", 60)),
        )
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
        print(f"Plano salvo em {out_path} ({len(plan.clips)} cortes via {model_used}).")
        return 0

    if args.command == "validate":
        plan = ClipPlan.model_validate_json(Path(args.plan_json).read_text(encoding="utf-8"))
        report = validate_clip_plan(
            plan,
            video_duration_sec=args.duration,
            min_duration_sec=float(v_cfg.get("min_duration_sec", 15)),
            max_duration_sec=float(v_cfg.get("max_duration_sec", 60)),
            max_overlap_ratio=float(v_cfg.get("max_overlap_ratio", 0.35)),
        )
        print(report.model_dump_json(indent=2))
        return 0

    if args.command == "render":
        source = Path(args.video)
        meta = probe_video(source)
        plan = ClipPlan.model_validate_json(Path(args.plan).read_text(encoding="utf-8"))
        report = validate_clip_plan(
            plan,
            video_duration_sec=meta.duration_sec,
            min_duration_sec=float(v_cfg.get("min_duration_sec", 15)),
            max_duration_sec=float(v_cfg.get("max_duration_sec", 60)),
            max_overlap_ratio=float(v_cfg.get("max_overlap_ratio", 0.35)),
        )
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        outputs: dict[str, str] = {}
        for clip in report.accepted:
            mp4_out = out_dir / f"{clip.clip_id}.mp4"
            render_clip(
                source,
                mp4_out,
                clip,
                width=int(v_cfg.get("width", 1080)),
                height=int(v_cfg.get("height", 1920)),
                fps=int(v_cfg.get("fps", 30)),
                crop_mode=v_cfg.get("crop_mode", "smart_upper"),
            )
            pack_md = out_dir / f"{clip.clip_id}_publish_pack.md"
            pack_md.write_text(build_publish_pack(clip, cfg.get("brand")), encoding="utf-8")
            outputs[clip.clip_id] = str(mp4_out)
            log_event(logger, "clip_rendered", clip_id=clip.clip_id, output=str(mp4_out))

        job_id = f"job_{uuid.uuid4().hex[:10]}"
        ClipForgeStorage(args.db).save_job(
            job_id=job_id,
            source_ref=str(source.name),
            model_used="plan-file",
            duration_sec=meta.duration_sec,
            report=report,
            output_paths=outputs,
        )
        print(f"Renderização concluída ({len(outputs)} cortes aceitos, {len(report.rejected)} rejeitados).")
        return 0

    if args.command == "history":
        rows = ClipForgeStorage(args.db).list_jobs(limit=args.limit)
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
