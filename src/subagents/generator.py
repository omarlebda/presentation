"""generator sub-agent.

Reads a StyleProfile + style-guide.md, plans a deck, and renders to .pptx via
the render_deck tool. The agent emits a structured DeckPlan via the tool call;
the tool itself does the deterministic rendering.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import structlog
from claude_agent_sdk import (
    AgentDefinition,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    create_sdk_mcp_server,
    tool,
)

from src.config import settings
from src.hooks.runs import write_run_log
from src.hooks.sdk_hooks import build_hooks
from src.hooks.validator import StyleGuideRules
from src.schema import (
    DeckPlan,
    GenerationResult,
    HookMode,
    RunLog,
    StyleProfile,
)
from src.subagents.qa_loop import run_qa_loop
from src.subagents.skill_generator import run_skill_generator
from src.tools.render_pptx import render_deck
from src.tools.style_guide import read_style_guide
from src.tools.thumbnails import render_thumbnails

log = structlog.get_logger()


# ---------- in-process MCP tool ----------


@tool(
    "render_deck",
    "Render a DeckPlan into a .pptx file using the named StyleProfile. "
    "Pass `plan` as a JSON object with keys: title, audience, slides[]. "
    "Each slide has: layout (title|section|agenda|two_column|image_left|stat_callout|bullets|quote|closing_cta), "
    "title, subtitle, bullets[], body, stat_value, stat_label, image_path, notes.",
    {"plan": dict, "profile_name": str, "output_name": str},
)
async def render_deck_tool(args: dict) -> dict:
    profile_path = settings.profiles_dir / f"{args['profile_name']}.json"
    if not profile_path.exists():
        return {
            "content": [
                {"type": "text", "text": f"Profile {args['profile_name']} not found"}
            ],
            "is_error": True,
        }

    profile = StyleProfile.model_validate_json(profile_path.read_text(encoding="utf-8"))

    try:
        plan = DeckPlan.model_validate(args["plan"])
    except Exception as e:
        return {
            "content": [{"type": "text", "text": f"Invalid plan: {e}"}],
            "is_error": True,
        }

    safe_name = "".join(c for c in args["output_name"] if c.isalnum() or c in "-_") or "deck"
    out_pptx = settings.outputs_dir / f"{safe_name}.pptx"
    out_plan = settings.outputs_dir / f"{safe_name}.plan.json"
    out_pptx.parent.mkdir(parents=True, exist_ok=True)

    render_deck(plan, profile, out_pptx)
    out_plan.write_text(plan.model_dump_json(indent=2), encoding="utf-8")

    thumbs_dir = settings.outputs_dir / f"{safe_name}-thumbs"
    thumbs = render_thumbnails(out_pptx, thumbs_dir)

    result = GenerationResult(
        deck_path=str(out_pptx),
        plan_path=str(out_plan),
        thumbnails=[str(p) for p in thumbs],
        profile=profile.name,
        slide_count=len(plan.slides),
    )
    return {
        "content": [
            {"type": "text", "text": f"Rendered: {result.model_dump_json()}"}
        ]
    }


# ---------- agent prompt ----------


GENERATOR_SYSTEM = """You are the **deck-generator** sub-agent.

Your job: produce a DeckPlan that matches the user's brief and the supplied
StyleProfile, then call `render_deck` exactly once to write the .pptx.

## DeckPlan schema (JSON)

```
{
  "title": str,
  "audience": str | null,
  "slides": [
    {
      "layout": "title" | "section" | "agenda" | "two_column" |
                "image_left" | "stat_callout" | "bullets" |
                "quote" | "closing_cta",
      "title": str | null,
      "subtitle": str | null,
      "bullets": [str, ...],            // for bullets / two_column / image_left
      "body": str | null,                // for section / quote / closing_cta
      "stat_value": str | null,          // for stat_callout, e.g. "128%"
      "stat_label": str | null,
      "image_path": str | null,          // path under assets/ or knowledge-base/
      "notes": str | null                // speaker notes
    }, ...
  ]
}
```

## Rules

- Always start with a `title` slide and end with a `closing_cta` slide.
- Use the profile's `rhythm` as a guide for slide ordering when reasonable.
- Pick layouts from the profile's `layouts` distribution; favor more frequent
  ones unless the content begs for a specific layout.
- NEVER invent off-palette colors or fonts — those are applied automatically
  by the renderer from the profile.
- Keep bullets short (≤ 12 words). If you have more than 5 bullets on one
  slide, split into two slides.
- Style guide rules override everything in this prompt.

After calling render_deck, stop. Do not produce additional output.
"""


def _system_with_context(profile: StyleProfile, style_guide: str) -> str:
    profile_summary = {
        "name": profile.name,
        "palette": profile.palette.model_dump(),
        "fonts": profile.fonts.model_dump(),
        "layouts": [l.model_dump() for l in profile.layouts],
        "rhythm": profile.rhythm,
        "notes": profile.notes,
    }
    return (
        GENERATOR_SYSTEM
        + "\n\n## Style profile\n```json\n"
        + json.dumps(profile_summary, indent=2)
        + "\n```\n\n## Style guide (overrides anything above)\n"
        + style_guide
    )


# ---------- options ----------


def build_generator_options(
    profile: StyleProfile,
    style_guide: str,
    *,
    mode: HookMode = "advisory",
    run_log: RunLog | None = None,
    max_retries: int = 3,
) -> ClaudeAgentOptions:
    server = create_sdk_mcp_server(
        name="generator-tools",
        version="0.1.0",
        tools=[render_deck_tool],
    )

    rules = StyleGuideRules.from_markdown(style_guide)
    hooks = (
        build_hooks(
            profile=profile,
            rules=rules,
            mode=mode,
            run_log=run_log,
            max_retries=max_retries,
        )
        if run_log is not None
        else {}
    )

    return ClaudeAgentOptions(
        mcp_servers={"gen": server},
        agents={
            "deck-generator": AgentDefinition(
                description="Plans and renders a presentation matching a style profile.",
                prompt=_system_with_context(profile, style_guide),
                tools=["mcp__gen__render_deck"],
                model="opus",
            ),
        },
        allowed_tools=["mcp__gen__render_deck"],
        model=settings.generator_model,
        permission_mode="bypassPermissions",
        hooks=hooks,
    )


# ---------- programmatic entrypoint ----------


async def run_generator(
    *,
    topic: str,
    audience: str | None,
    slide_count: int,
    profile_name: str,
    outline: str | None = None,
    output_name: str | None = None,
    mode: HookMode = "advisory",
    max_retries: int = 3,
    qa_threshold: int = 80,
    qa_max_cycles: int = 2,
    on_event: Any = None,
) -> tuple[Path, RunLog]:
    """Skill-driven generation orchestrator.

    Delegates authoring to `run_skill_generator` (which uses the official PPTX
    Skill via the Claude Agent SDK with Bash/Read/Write/Edit tools — no
    hardcoded layouts). Wraps with a run log and the post-hoc QA vision loop.
    `profile_name` and `mode` are accepted for API compatibility but the
    Skill-driven path doesn't use the deterministic plan validator.
    """
    style_guide = read_style_guide()
    output_name = output_name or f"deck-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}"
    run_log = RunLog(stem=output_name, profile=profile_name, mode=mode)

    log.info(
        "generator.start",
        topic=topic,
        profile=profile_name,
        slides=slide_count,
        mode=mode,
        path="skill",
    )

    try:
        out_pptx = await run_skill_generator(
            topic=topic,
            audience=audience,
            slide_count=slide_count,
            outline=outline,
            output_name=output_name,
            on_event=on_event,
        )
    except Exception as e:
        run_log.error = str(e)
        run_log.final_status = "failed"
        run_log.finished_at = datetime.utcnow()
        write_run_log(run_log)
        raise

    # ---- Visual QA loop (post-hoc on the Skill-produced deck) ----
    # The Skill path doesn't emit a structured DeckPlan, so QA's slide-revision
    # step (which mutates a plan) can't run. We still score the deck via vision
    # for visibility — but skip the revise sub-step by setting max_cycles=1.
    if out_pptx.exists():
        try:
            from src.tools.thumbnails import render_thumbnails as _rt
            from src.subagents.qa_reviewer import qa_review as _qa
            from src.schema import DeckPlan as _DP, SlidePlan as _SP

            stem = out_pptx.stem
            thumbs_dir = settings.outputs_dir / f"{stem}-thumbs"
            thumbs = _rt(out_pptx, thumbs_dir)

            if on_event:
                await on_event(_QAEventEnvelope(name="qa_thumbnails", data={"count": len(thumbs)}))

            if thumbs:
                # Build a minimal stand-in plan so qa_review's prompt can list slides.
                stand_in = _DP(
                    title=topic,
                    slides=[_SP(layout="other", title=f"Slide {i}") for i in range(len(thumbs))],
                )
                qa_report = await _qa(
                    profile=None,  # Skill path = no extracted profile
                    plan=stand_in,
                    thumbnails=thumbs,
                    style_guide=style_guide,
                    threshold=qa_threshold,
                )
                qa_report.cycles = 1
                run_log.qa = qa_report
                if on_event:
                    await on_event(
                        _QAEventEnvelope(
                            name="qa_score",
                            data={
                                "cycle": 1,
                                "aggregate": qa_report.aggregate_score,
                                "failing": qa_report.failing_slide_indices,
                                "summary": qa_report.summary,
                                "slides": [s.model_dump() for s in qa_report.slides],
                            },
                        )
                    )
            else:
                if on_event:
                    await on_event(
                        _QAEventEnvelope(
                            name="qa_skipped",
                            data={"reason": "no thumbnails (LibreOffice missing or render failed)"},
                        )
                    )
        except Exception as e:
            log.warning("qa.loop_failed", err=str(e))

    run_log.deck_path = str(out_pptx) if out_pptx.exists() else None
    run_log.finished_at = datetime.utcnow()
    run_log.final_status = "ok" if out_pptx.exists() else "failed"

    write_run_log(run_log)
    log.info(
        "generator.done",
        out=str(out_pptx),
        status=run_log.final_status,
        qa=run_log.qa.aggregate_score if run_log.qa else None,
    )
    return out_pptx, run_log


class _QAEventEnvelope:
    """Tiny shim so QA events flow through the same on_event consumer in the API
    that handles SDK message blocks. The API renderer detects this type and
    forwards the named event verbatim."""

    def __init__(self, name: str, data: dict) -> None:
        self.qa_event_name = name
        self.qa_event_data = data
