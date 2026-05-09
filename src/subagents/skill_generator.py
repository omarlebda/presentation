"""Skill-driven generator.

Replaces the hardcoded `render_deck` MCP tool with the official Anthropic PPTX
Skill loaded into the agent's system prompt. The agent uses Bash + Read +
Write + Edit + Glob to:

  1. Analyze the user's source decks via the Skill's scripts
     (`python -m markitdown`, `python <skill>/scripts/thumbnail.py`)
  2. Decide a layout/palette/font strategy that matches the source style
  3. Author a new deck — either via `pptxgenjs` (from-scratch path) or by
     unpacking, editing, and repacking a template (editing path)
  4. Save the result to `outputs/<output_name>.pptx`

Nothing is hardcoded: the agent picks layouts, colors, fonts, and structure
on its own using Skill instructions and the source-deck analysis.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import structlog
from claude_agent_sdk import (
    AgentDefinition,
    ClaudeAgentOptions,
    ClaudeSDKClient,
)

from src.config import REPO_ROOT, settings
from src.tools.style_guide import read_style_guide

log = structlog.get_logger()

SKILL_ROOT = REPO_ROOT / "src" / "skills" / "pptx"
RUNTIME_ROOT = REPO_ROOT / "runtime"


def _build_system_prompt(
    *,
    topic: str,
    audience: str | None,
    slide_count: int,
    output_name: str,
    outline: str | None,
    style_guide: str,
    source_decks: list[Path],
) -> str:
    """Compact system prompt. The Skill's markdown lives on disk under
    `src/skills/pptx/` — the agent reads them itself rather than inlining
    20+ KB and blowing past Windows' 32 KB command-line limit."""

    def _rel(p: Path) -> str:
        try:
            return str(p.resolve().relative_to(REPO_ROOT))
        except ValueError:
            return str(p)

    sources = "\n".join(f"- `{_rel(p)}`" for p in source_decks)
    outline_block = f"\n\nUser outline (a guide, refine freely):\n{outline}\n" if outline else ""

    return f"""You are a senior presentation designer. Study the user's existing decks and produce a new one matching their house style. Use the official Anthropic **PPTX Skill** vendored at `src/skills/pptx/`.

## Required first step

Read these files BEFORE starting. They're the Skill's instructions kept on disk to save context:

1. `src/skills/pptx/SKILL.md`
2. `src/skills/pptx/pptxgenjs.md`  (creating from scratch)
3. `src/skills/pptx/editing.md`    (template-edit flow)

## Working environment

- CWD: `{REPO_ROOT}`
- Source decks (study these):
{sources}
- Output target: `outputs/{output_name}.pptx` — write the final deck here, ONLY here.
- Node runtime: `runtime/` has `pptxgenjs` installed. Place any `.js` script INSIDE `runtime/` so `require('pptxgenjs')` resolves; run via `node <script>` from the `runtime/` directory.
- Helpful commands:
  - `python -m markitdown <deck.pptx>` — text extraction
  - `python src/skills/pptx/scripts/thumbnail.py <deck.pptx> <out_prefix>` — thumbnail grid (then Read the resulting `.jpg` for visual analysis)
  - `python src/skills/pptx/scripts/office/unpack.py <deck.pptx> <dir>` — raw XML

## Workflow

1. **Analyze** at least one source deck: thumbnail it + Read the image, run markitdown for text. Note palette (hex), fonts, layout patterns, slide rhythm, logos/motifs.
2. **Author** a `runtime/build.js` per `pptxgenjs.md`. Match the source palette and fonts. Save the final `.pptx` to `outputs/{output_name}.pptx` (use the absolute path or `../outputs/{output_name}.pptx` from inside `runtime/`).
3. **Self-review**: thumbnail the result and Read it. Fix overlapping text, off-palette colors, or empty slides by editing `build.js` and re-running.

## Brief

- Topic: {topic}
- Audience: {audience or "general professional audience"}
- Slide count: ~{slide_count} (±2)
- Output filename: `{output_name}.pptx`{outline_block}

## Hard rules

- Use ONLY colors and fonts that come from the source decks (or close matches). No off-brand additions.
- Every slide needs a visual element — no text-only slides.
- Max 5 bullets per slide.
- Start with a title slide. End with a clear next step (NOT a generic "Thank you").
- The output file MUST exist at `outputs/{output_name}.pptx` when you stop.

## Style guide (overrides anything above on conflict)

{style_guide}
"""


async def run_skill_generator(
    *,
    topic: str,
    audience: str | None,
    slide_count: int,
    profile_name: str | None = None,  # accepted for API compat; unused here
    outline: str | None = None,
    output_name: str | None = None,
    on_event: Any = None,
) -> Path:
    output_name = output_name or f"deck-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}"
    out_pptx = settings.outputs_dir / f"{output_name}.pptx"
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)

    source_decks = sorted(settings.knowledge_base_dir.glob("*.pptx"))
    if not source_decks:
        raise FileNotFoundError(
            f"No source .pptx files in {settings.knowledge_base_dir}. "
            "Add at least one deck to the knowledge base first."
        )

    style_guide = read_style_guide()
    system_prompt = _build_system_prompt(
        topic=topic,
        audience=audience,
        slide_count=slide_count,
        output_name=output_name,
        outline=outline,
        style_guide=style_guide,
        source_decks=source_decks,
    )

    options = ClaudeAgentOptions(
        cwd=str(REPO_ROOT),
        agents={
            "pptx-designer": AgentDefinition(
                description=(
                    "Studies the user's existing decks and produces a new presentation "
                    "matching their style, using the official PPTX Skill."
                ),
                prompt=system_prompt,
                tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep"],
                model="opus",
            ),
        },
        allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep"],
        model=settings.generator_model,
        permission_mode="bypassPermissions",
        system_prompt=system_prompt,
    )

    user_prompt = (
        f"Build the deck per the brief in your system prompt. "
        f"Output filename: `{output_name}.pptx`. Begin by analyzing the source decks."
    )

    log.info(
        "skill_generator.start",
        topic=topic,
        slides=slide_count,
        sources=len(source_decks),
        output=str(out_pptx),
    )

    async with ClaudeSDKClient(options=options) as client:
        await client.query(user_prompt)
        async for msg in client.receive_response():
            if on_event is not None:
                await on_event(msg)

    if not out_pptx.exists():
        raise RuntimeError(
            f"Agent finished but {out_pptx} was not produced. Check the run log."
        )

    log.info("skill_generator.done", out=str(out_pptx))
    return out_pptx
