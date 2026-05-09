"""Run log persistence — one .run.json per generation under outputs/."""

from __future__ import annotations

import json
from pathlib import Path

from src.config import settings
from src.schema import RunLog


def run_log_path(stem: str) -> Path:
    return settings.outputs_dir / f"{stem}.run.json"


def write_run_log(log: RunLog) -> Path:
    out = run_log_path(log.stem)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(log.model_dump_json(indent=2), encoding="utf-8")
    return out


def read_run_log(stem: str) -> RunLog | None:
    p = run_log_path(stem)
    if not p.exists():
        return None
    return RunLog.model_validate_json(p.read_text(encoding="utf-8"))


def list_run_logs() -> list[RunLog]:
    out: list[RunLog] = []
    for p in sorted(settings.outputs_dir.glob("*.run.json"), key=lambda x: -x.stat().st_mtime):
        try:
            out.append(RunLog.model_validate_json(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out
