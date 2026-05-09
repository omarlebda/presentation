"""qa-reviewer — Claude vision pass over rendered slide thumbnails.

Scores each slide against the StyleProfile and returns a structured QAReport.
We use the Anthropic SDK directly (rather than the Agent SDK) because this is
a single multimodal call with tool-use-shaped output — no tool routing needed.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import structlog
from anthropic import AsyncAnthropic

from src.config import settings
from src.schema import DeckPlan, QAReport, SlideScore, StyleProfile

log = structlog.get_logger()


# JSON-schema for the structured response (delivered via tool_use)
_QA_TOOL_SCHEMA = {
    "name": "submit_qa_report",
    "description": "Submit a per-slide QA report for the deck.",
    "input_schema": {
        "type": "object",
        "properties": {
            "aggregate_score": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100,
                "description": "Overall deck score 0-100.",
            },
            "summary": {
                "type": "string",
                "description": "1-2 sentence verdict.",
            },
            "slides": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "index": {"type": "integer", "minimum": 0},
                        "score": {"type": "integer", "minimum": 0, "maximum": 100},
                        "issues": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Concrete observed problems (centered body text, repeated layout, contrast, AI-tells, off-rhythm).",
                        },
                        "suggestion": {
                            "type": "string",
                            "description": "One actionable change to lift the score.",
                        },
                    },
                    "required": ["index", "score", "issues"],
                },
            },
        },
        "required": ["aggregate_score", "summary", "slides"],
    },
}


_SYSTEM = """You are a senior presentation designer reviewing a deck against the user's style profile.

Score each slide 0-100 on:
- **Style fidelity** (palette/fonts match the profile, layout fits the rhythm)
- **Information density** (≤ 5 bullets per slide, scannable)
- **Visual quality** (no centered body text, no default-blue, no accent lines under titles, contrast ok, no repeated layouts in a row)
- **AI tells** (text-only slides, identical layouts, generic Thank-You closers)

Return your verdict by calling `submit_qa_report` exactly once. Do not explain in prose; the tool call IS the answer.
"""


def _img_block(path: Path) -> dict:
    data = base64.standard_b64encode(path.read_bytes()).decode()
    media = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": media, "data": data},
    }


def _profile_summary(profile: StyleProfile | None) -> str:
    if profile is None:
        return "(no extracted profile — score the deck against the user's style guide and on overall design quality)"
    return json.dumps(
        {
            "palette": profile.palette.model_dump(),
            "fonts": profile.fonts.model_dump(),
            "layouts": [l.model_dump() for l in profile.layouts[:8]],
            "rhythm": profile.rhythm,
        },
        indent=2,
    )


async def qa_review(
    *,
    profile: StyleProfile | None,
    plan: DeckPlan,
    thumbnails: list[Path],
    style_guide: str,
    threshold: int = 80,
) -> QAReport:
    if not thumbnails:
        # Nothing to review — return an empty report so the loop short-circuits.
        return QAReport(
            aggregate_score=100,
            threshold=threshold,
            summary="QA skipped — no thumbnails available (LibreOffice missing or render failed).",
        )

    client = AsyncAnthropic(api_key=settings.anthropic_api_key or None)

    content: list[dict] = [
        {
            "type": "text",
            "text": (
                "Style profile to validate against:\n```json\n"
                + _profile_summary(profile)
                + "\n```\n\nStyle guide rules:\n"
                + style_guide
                + "\n\nDeck plan (for context — slide layouts the renderer used):\n```json\n"
                + json.dumps(
                    [
                        {
                            "index": i,
                            "layout": s.layout,
                            "title": (s.title or "")[:60],
                        }
                        for i, s in enumerate(plan.slides)
                    ],
                    indent=2,
                )
                + "\n```\n\nReview the slide thumbnails below."
            ),
        }
    ]
    for i, p in enumerate(thumbnails):
        content.append({"type": "text", "text": f"Slide {i}:"})
        content.append(_img_block(p))

    log.info("qa.review.start", n_slides=len(thumbnails))
    resp = await client.messages.create(
        model=settings.qa_model,
        max_tokens=4000,
        system=_SYSTEM,
        tools=[_QA_TOOL_SCHEMA],
        tool_choice={"type": "tool", "name": "submit_qa_report"},
        messages=[{"role": "user", "content": content}],
    )

    payload: dict | None = None
    for block in resp.content:
        if block.type == "tool_use" and block.name == "submit_qa_report":
            payload = block.input  # type: ignore[assignment]
            break

    if not payload:
        log.warning("qa.review.no_tool_use")
        return QAReport(
            aggregate_score=0,
            threshold=threshold,
            summary="QA call returned no structured result.",
        )

    slides = [SlideScore(**s) for s in payload.get("slides", [])]
    failing = [s.index for s in slides if s.score < threshold]
    report = QAReport(
        aggregate_score=int(payload.get("aggregate_score", 0)),
        threshold=threshold,
        summary=payload.get("summary"),
        slides=slides,
        failing_slide_indices=failing,
    )
    log.info(
        "qa.review.done",
        aggregate=report.aggregate_score,
        failing=len(failing),
    )
    return report
