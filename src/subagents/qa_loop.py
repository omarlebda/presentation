"""QA retry loop and single-slide revision.

After the deck is initially rendered, we:
  1. Generate thumbnails (LibreOffice → PDF → PNG via PyMuPDF)
  2. Run qa_reviewer to score every slide
  3. If aggregate < threshold, ask the LLM to revise the failing slides
     (one structured tool-call per cycle covering all failing indices)
  4. Re-render and re-review, capped at `max_cycles` (default 2 cycles)

Degrades gracefully when:
- LibreOffice isn't available  → returns score=100, summary="skipped"
- ANTHROPIC_API_KEY not set    → vision call fails; we log and skip
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Awaitable, Callable

import structlog
from anthropic import AsyncAnthropic

from src.config import settings
from src.schema import DeckPlan, QAReport, SlidePlan, StyleProfile
from src.subagents.qa_reviewer import qa_review
from src.tools.render_pptx import render_deck
from src.tools.thumbnails import render_thumbnails

log = structlog.get_logger()


_REVISE_TOOL = {
    "name": "submit_revised_slides",
    "description": "Submit revised SlidePlans for the failing slide indices.",
    "input_schema": {
        "type": "object",
        "properties": {
            "slides": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "index": {"type": "integer"},
                        "layout": {
                            "type": "string",
                            "enum": [
                                "title",
                                "section",
                                "agenda",
                                "two_column",
                                "image_left",
                                "image_right",
                                "stat_callout",
                                "bullets",
                                "quote",
                                "closing_cta",
                                "other",
                            ],
                        },
                        "title": {"type": ["string", "null"]},
                        "subtitle": {"type": ["string", "null"]},
                        "bullets": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "body": {"type": ["string", "null"]},
                        "stat_value": {"type": ["string", "null"]},
                        "stat_label": {"type": ["string", "null"]},
                        "image_path": {"type": ["string", "null"]},
                        "notes": {"type": ["string", "null"]},
                    },
                    "required": ["index", "layout"],
                },
            }
        },
        "required": ["slides"],
    },
}


async def revise_slides(
    *,
    profile: StyleProfile,
    plan: DeckPlan,
    style_guide: str,
    failing_indices: list[int],
    qa: QAReport,
) -> dict[int, SlidePlan]:
    """Ask the LLM to produce revised SlidePlans for `failing_indices`."""
    if not failing_indices:
        return {}

    client = AsyncAnthropic(api_key=settings.anthropic_api_key or None)

    issues_by_index = {s.index: s for s in qa.slides}
    targets = []
    for idx in failing_indices:
        if idx >= len(plan.slides):
            continue
        original = plan.slides[idx]
        score = issues_by_index.get(idx)
        targets.append(
            {
                "index": idx,
                "current": original.model_dump(),
                "qa_score": score.score if score else None,
                "qa_issues": score.issues if score else [],
                "qa_suggestion": score.suggestion if score else None,
            }
        )

    system = (
        "You are revising specific slides in a presentation that scored below threshold "
        "during visual QA. For each target slide, return a revised SlidePlan that fixes "
        "the listed issues while staying on-style. Use only layouts that exist in the "
        "profile. Keep titles short and bullets ≤ 5.\n\n"
        f"Profile palette/fonts/layouts:\n```json\n"
        f"{json.dumps({'palette': profile.palette.model_dump(), 'fonts': profile.fonts.model_dump(), 'layouts': [l.model_dump() for l in profile.layouts]}, indent=2)}\n```"
    )

    user = (
        "Style guide:\n"
        + style_guide
        + "\n\nDeck title: "
        + plan.title
        + "\n\nRevise these slides. Keep the same `index` for each so the renderer can place them.\n"
        + json.dumps(targets, indent=2)
    )

    log.info("qa.revise.start", n_targets=len(targets))
    resp = await client.messages.create(
        model=settings.generator_model,
        max_tokens=4000,
        system=system,
        tools=[_REVISE_TOOL],
        tool_choice={"type": "tool", "name": "submit_revised_slides"},
        messages=[{"role": "user", "content": user}],
    )

    revised: dict[int, SlidePlan] = {}
    for block in resp.content:
        if block.type == "tool_use" and block.name == "submit_revised_slides":
            for s in block.input.get("slides", []):
                idx = int(s["index"])
                # Drop `index` before validating
                payload = {k: v for k, v in s.items() if k != "index"}
                try:
                    revised[idx] = SlidePlan.model_validate(payload)
                except Exception as e:
                    log.warning("qa.revise.invalid_slide", index=idx, err=str(e))
            break
    log.info("qa.revise.done", n_revised=len(revised))
    return revised


EventHandler = Callable[[str, dict], Awaitable[None]]


async def run_qa_loop(
    *,
    profile: StyleProfile,
    plan: DeckPlan,
    style_guide: str,
    deck_path: Path,
    threshold: int = 80,
    max_cycles: int = 2,
    on_event: EventHandler | None = None,
) -> tuple[DeckPlan, QAReport]:
    """Render thumbnails, score, optionally revise + re-render. Returns the
    final plan and final QAReport."""
    stem = deck_path.stem
    thumbs_dir = settings.outputs_dir / f"{stem}-thumbs"

    # Initial thumbnails
    thumbs = render_thumbnails(deck_path, thumbs_dir)
    if on_event:
        await on_event("qa_thumbnails", {"count": len(thumbs)})

    if not thumbs:
        report = QAReport(
            aggregate_score=100,
            threshold=threshold,
            summary="QA skipped — no thumbnails (LibreOffice missing or render failed).",
        )
        if on_event:
            await on_event("qa_skipped", {"reason": report.summary})
        return plan, report

    cycle = 0
    final_report: QAReport | None = None
    while cycle < max_cycles:
        cycle += 1
        try:
            report = await qa_review(
                profile=profile,
                plan=plan,
                thumbnails=thumbs,
                style_guide=style_guide,
                threshold=threshold,
            )
        except Exception as e:
            log.warning("qa.review_failed", err=str(e))
            report = QAReport(
                aggregate_score=0,
                threshold=threshold,
                summary=f"QA review failed: {e}",
            )
        report.cycles = cycle
        final_report = report
        if on_event:
            await on_event(
                "qa_score",
                {
                    "cycle": cycle,
                    "aggregate": report.aggregate_score,
                    "failing": report.failing_slide_indices,
                    "summary": report.summary,
                    "slides": [s.model_dump() for s in report.slides],
                },
            )

        if report.aggregate_score >= threshold or not report.failing_slide_indices:
            break
        if cycle >= max_cycles:
            break

        # Revise failing slides
        revised = await revise_slides(
            profile=profile,
            plan=plan,
            style_guide=style_guide,
            failing_indices=report.failing_slide_indices,
            qa=report,
        )
        if not revised:
            log.info("qa.no_revisions_returned")
            break

        new_slides = list(plan.slides)
        for idx, sp in revised.items():
            if 0 <= idx < len(new_slides):
                new_slides[idx] = sp
        plan = DeckPlan(title=plan.title, audience=plan.audience, slides=new_slides)

        if on_event:
            await on_event(
                "qa_revised",
                {"cycle": cycle, "indices": sorted(revised.keys())},
            )

        # Re-render whole deck
        render_deck(plan, profile, deck_path)
        thumbs = render_thumbnails(deck_path, thumbs_dir)

    assert final_report is not None
    return plan, final_report
