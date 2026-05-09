"""FastAPI surface for the AI Presentation Generator (P1: profiles only)."""

from __future__ import annotations

import asyncio
import json
import shutil
from datetime import datetime
from pathlib import Path

import structlog
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from src.config import settings
from src.hooks.runs import list_run_logs, read_run_log, write_run_log
from src.schema import DeckPlan, HookMode, QAReport, StyleProfile
from src.subagents.generator import run_generator
from src.subagents.qa_loop import revise_slides
from src.subagents.qa_reviewer import qa_review
from src.tools.extract_style import build_profile
from src.tools.render_pptx import render_deck
from src.tools.style_guide import read_style_guide, write_style_guide
from src.tools.thumbnails import render_thumbnails

log = structlog.get_logger()

app = FastAPI(title="AI Presentation Generator", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- helpers ----------

def _profiles_dir() -> Path:
    settings.profiles_dir.mkdir(parents=True, exist_ok=True)
    return settings.profiles_dir


def _kb_dir() -> Path:
    settings.knowledge_base_dir.mkdir(parents=True, exist_ok=True)
    return settings.knowledge_base_dir


def _profile_path(name: str) -> Path:
    safe = "".join(c for c in name if c.isalnum() or c in "-_") or "default"
    return _profiles_dir() / f"{safe}.json"


# ---------- /health ----------

@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# ---------- /knowledge-base ----------

class DeckInfo(BaseModel):
    filename: str
    size_bytes: int


@app.get("/knowledge-base", response_model=list[DeckInfo])
def list_decks() -> list[DeckInfo]:
    return [
        DeckInfo(filename=p.name, size_bytes=p.stat().st_size)
        for p in sorted(_kb_dir().glob("*.pptx"))
    ]


@app.post("/knowledge-base/upload")
async def upload_deck(file: UploadFile = File(...)) -> DeckInfo:
    if not file.filename or not file.filename.lower().endswith((".pptx", ".ppt")):
        raise HTTPException(400, "Only .pptx/.ppt files are accepted")
    target = _kb_dir() / file.filename
    with target.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    return DeckInfo(filename=target.name, size_bytes=target.stat().st_size)


@app.delete("/knowledge-base/{filename}")
def delete_deck(filename: str) -> dict:
    target = _kb_dir() / filename
    if not target.exists():
        raise HTTPException(404, "Not found")
    target.unlink()
    return {"deleted": filename}


# ---------- /profiles ----------

@app.get("/profiles")
def list_profiles() -> list[dict]:
    out = []
    for path in sorted(_profiles_dir().glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            out.append(
                {
                    "name": data.get("name", path.stem),
                    "created_at": data.get("created_at"),
                    "decks": len(data.get("source_decks", [])),
                    "primary": data.get("palette", {}).get("primary"),
                }
            )
        except Exception as e:
            log.warning("profile.read_failed", path=str(path), err=str(e))
    return out


@app.get("/profiles/{name}")
def get_profile(name: str) -> JSONResponse:
    path = _profile_path(name)
    if not path.exists():
        raise HTTPException(404, "Profile not found")
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")))


@app.delete("/profiles/{name}")
def delete_profile(name: str) -> dict:
    path = _profile_path(name)
    if not path.exists():
        raise HTTPException(404, "Profile not found")
    path.unlink()
    return {"deleted": name}


@app.post("/profiles")
async def ingest_profile(payload: dict) -> EventSourceResponse:
    """Ingest the knowledge-base into a named profile, streaming progress as SSE."""
    name = payload.get("name", "default")
    folder = Path(payload.get("folder") or _kb_dir())

    decks = sorted(folder.glob("*.pptx"))
    if not decks:
        raise HTTPException(400, f"No .pptx files in {folder}")

    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    async def producer() -> None:
        try:
            await queue.put({"event": "started", "data": {"n_decks": len(decks)}})
            await asyncio.sleep(0)  # yield

            # Progressive: extract each deck individually so the UI can show ticks
            from src.tools.extract_style import extract_deck_features

            features = []
            for i, p in enumerate(decks):
                await queue.put(
                    {"event": "deck", "data": {"index": i, "path": p.name, "status": "parsing"}}
                )
                feat = await asyncio.to_thread(extract_deck_features, p)
                features.append(feat)
                await queue.put(
                    {
                        "event": "deck",
                        "data": {
                            "index": i,
                            "path": p.name,
                            "status": "done",
                            "slides": feat["slide_count"],
                        },
                    }
                )

            await queue.put({"event": "aggregating", "data": {}})
            profile = await asyncio.to_thread(build_profile, name, decks)
            out = _profile_path(name)
            out.write_text(profile.model_dump_json(indent=2), encoding="utf-8")

            await queue.put(
                {
                    "event": "done",
                    "data": {
                        "name": profile.name,
                        "profile_path": str(out),
                        "primary": profile.palette.primary,
                        "secondary": profile.palette.secondary,
                        "accent": profile.palette.accent,
                        "title_font": profile.fonts.title.model_dump(),
                        "body_font": profile.fonts.body.model_dump(),
                        "layouts": [l.model_dump() for l in profile.layouts[:8]],
                        "rhythm": profile.rhythm,
                    },
                }
            )
        except Exception as e:
            log.exception("ingest.failed")
            await queue.put({"event": "error", "data": {"message": str(e)}})
        finally:
            await queue.put(None)

    asyncio.create_task(producer())

    async def event_stream():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield {"event": item["event"], "data": json.dumps(item["data"])}

    return EventSourceResponse(event_stream())


# ---------- /style-guide ----------


class StyleGuide(BaseModel):
    content: str


@app.get("/style-guide", response_model=StyleGuide)
def get_style_guide() -> StyleGuide:
    return StyleGuide(content=read_style_guide())


@app.put("/style-guide", response_model=StyleGuide)
def put_style_guide(payload: StyleGuide) -> StyleGuide:
    write_style_guide(payload.content)
    return StyleGuide(content=read_style_guide())


# ---------- /generate ----------


class GenerateRequest(BaseModel):
    topic: str
    audience: str | None = None
    slide_count: int = 12
    profile_name: str = "default"
    outline: str | None = None
    output_name: str | None = None
    mode: HookMode = "advisory"
    max_retries: int = 3


@app.post("/generate")
async def generate(payload: GenerateRequest) -> EventSourceResponse:
    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    async def on_event(msg: object) -> None:
        try:
            # QA events come wrapped in _QAEventEnvelope; pass through verbatim
            if hasattr(msg, "qa_event_name"):
                await queue.put(
                    {
                        "event": getattr(msg, "qa_event_name"),
                        "data": getattr(msg, "qa_event_data", {}),
                    }
                )
                return

            cls_name = type(msg).__name__
            payload_data: dict[str, object] = {"type": cls_name}

            content = getattr(msg, "content", None)
            if content:
                pieces = []
                for block in content:
                    if hasattr(block, "name") and hasattr(block, "input"):
                        pieces.append(
                            {
                                "tool": getattr(block, "name", None),
                                "input_keys": list((getattr(block, "input", {}) or {}).keys()),
                            }
                        )
                    elif hasattr(block, "text"):
                        text = (block.text or "")[:300]
                        if text:
                            pieces.append({"text": text})
                if pieces:
                    payload_data["blocks"] = pieces

            await queue.put({"event": "agent", "data": payload_data})
        except Exception as e:
            await queue.put({"event": "agent", "data": {"err": str(e)}})

    async def producer() -> None:
        try:
            await queue.put(
                {
                    "event": "started",
                    "data": {"topic": payload.topic, "mode": payload.mode},
                }
            )
            out_path, run_log = await run_generator(
                topic=payload.topic,
                audience=payload.audience,
                slide_count=payload.slide_count,
                profile_name=payload.profile_name,
                outline=payload.outline,
                output_name=payload.output_name,
                mode=payload.mode,
                max_retries=payload.max_retries,
                on_event=on_event,
            )

            stem = out_path.stem
            thumbs_dir = settings.outputs_dir / f"{stem}-thumbs"
            thumbs = (
                sorted(thumbs_dir.glob("slide-*.png")) if thumbs_dir.exists() else []
            )

            await queue.put(
                {
                    "event": "done",
                    "data": {
                        "deck_path": str(out_path),
                        "filename": out_path.name,
                        "stem": stem,
                        "thumbnails": [p.name for p in thumbs],
                        "run_status": run_log.final_status,
                        "violations": len(
                            [v for e in run_log.events for v in e.violations]
                        ),
                        "retries": run_log.retries,
                        "qa": (
                            run_log.qa.model_dump(mode="json") if run_log.qa else None
                        ),
                    },
                }
            )
        except Exception as e:
            log.exception("generate.failed")
            await queue.put({"event": "error", "data": {"message": str(e)}})
        finally:
            await queue.put(None)

    asyncio.create_task(producer())

    async def event_stream():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield {"event": item["event"], "data": json.dumps(item["data"])}

    return EventSourceResponse(event_stream())


# ---------- /outputs/* ----------


@app.get("/outputs/{filename}")
def download_output(filename: str):
    """Serve a generated deck (.pptx) or a thumbnail (slide-XX.png from a -thumbs subdir)."""
    from fastapi.responses import FileResponse

    candidate = settings.outputs_dir / filename
    if candidate.exists() and candidate.is_file():
        return FileResponse(candidate, filename=filename)
    raise HTTPException(404, "Not found")


@app.get("/outputs/{stem}/thumbs/{name}")
def download_thumbnail(stem: str, name: str):
    from fastapi.responses import FileResponse

    candidate = settings.outputs_dir / f"{stem}-thumbs" / name
    if candidate.exists() and candidate.is_file():
        return FileResponse(candidate, media_type="image/png")
    raise HTTPException(404, "Not found")


@app.get("/outputs")
def list_outputs() -> list[dict]:
    out = []
    for p in sorted(settings.outputs_dir.glob("*.pptx"), key=lambda x: -x.stat().st_mtime):
        run = read_run_log(p.stem)
        out.append(
            {
                "filename": p.name,
                "stem": p.stem,
                "size_bytes": p.stat().st_size,
                "created_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
                "run_status": run.final_status if run else None,
                "violations": (
                    sum(len(e.violations) for e in run.events) if run else 0
                ),
                "retries": run.retries if run else 0,
            }
        )
    return out


# ---------- /runs ----------


@app.get("/runs")
def list_runs() -> list[dict]:
    return [r.model_dump(mode="json") for r in list_run_logs()]


@app.get("/runs/{stem}")
def get_run(stem: str) -> JSONResponse:
    run = read_run_log(stem)
    if run is None:
        raise HTTPException(404, "Run log not found")
    return JSONResponse(run.model_dump(mode="json"))


# ---------- /decks/:stem/slides/:idx/regenerate ----------


class RegenerateSlideRequest(BaseModel):
    instruction: str | None = None


@app.post("/decks/{stem}/slides/{idx}/regenerate")
async def regenerate_slide(
    stem: str, idx: int, payload: RegenerateSlideRequest
) -> dict:
    pptx_path = settings.outputs_dir / f"{stem}.pptx"
    plan_path = settings.outputs_dir / f"{stem}.plan.json"
    if not pptx_path.exists() or not plan_path.exists():
        raise HTTPException(404, "Deck or plan not found")

    run = read_run_log(stem)
    if run is None:
        raise HTTPException(404, "Run log not found — was this deck generated by the agent?")

    profile_path = settings.profiles_dir / f"{run.profile}.json"
    if not profile_path.exists():
        raise HTTPException(404, f"Profile {run.profile} not found")

    profile = StyleProfile.model_validate_json(
        profile_path.read_text(encoding="utf-8")
    )
    plan = DeckPlan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    if idx < 0 or idx >= len(plan.slides):
        raise HTTPException(400, f"Slide index out of range (0..{len(plan.slides) - 1})")

    style_guide = read_style_guide()

    # Build a synthetic QA report carrying the user's instruction as a "suggestion".
    from src.schema import QAReport, SlideScore

    suggestion = payload.instruction or "Improve quality and on-style fidelity."
    synthetic_qa = QAReport(
        aggregate_score=0,
        threshold=80,
        summary="manual single-slide regenerate",
        slides=[
            SlideScore(
                index=idx,
                score=0,
                issues=["user requested regeneration"],
                suggestion=suggestion,
            )
        ],
        failing_slide_indices=[idx],
    )

    revised = await revise_slides(
        profile=profile,
        plan=plan,
        style_guide=style_guide,
        failing_indices=[idx],
        qa=synthetic_qa,
    )
    if idx not in revised:
        raise HTTPException(502, "Revision did not produce a slide for this index")

    plan.slides[idx] = revised[idx]
    plan_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")

    render_deck(plan, profile, pptx_path)
    thumbs_dir = settings.outputs_dir / f"{stem}-thumbs"
    thumbs = render_thumbnails(pptx_path, thumbs_dir)

    # Re-score (best effort)
    new_qa: QAReport | None = None
    if thumbs:
        try:
            new_qa = await qa_review(
                profile=profile,
                plan=plan,
                thumbnails=thumbs,
                style_guide=style_guide,
                threshold=run.qa.threshold if run.qa else 80,
            )
            run.qa = new_qa
            write_run_log(run)
        except Exception as e:
            log.warning("qa.review_after_regenerate_failed", err=str(e))

    return {
        "stem": stem,
        "slide_index": idx,
        "thumbnails": [p.name for p in thumbs],
        "qa": new_qa.model_dump(mode="json") if new_qa else None,
        "filename": pptx_path.name,
    }
