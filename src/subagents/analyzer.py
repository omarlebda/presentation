"""style-analyzer sub-agent.

Wraps the deterministic extract_style pipeline as an in-process MCP tool the
agent can call, then asks the model to add a short qualitative `notes` field
describing the corpus's overall feel.
"""

from __future__ import annotations

from pathlib import Path

import structlog
from claude_agent_sdk import (
    AgentDefinition,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    create_sdk_mcp_server,
    tool,
)

from src.config import settings
from src.schema import StyleProfile
from src.tools.extract_style import build_profile

log = structlog.get_logger()


# ---------- in-process MCP tools ----------


@tool(
    "ingest_decks",
    "Extract a deterministic StyleProfile from every .pptx in a folder. "
    "Writes profiles/<name>.json and returns a brief summary.",
    {"folder": str, "name": str},
)
async def ingest_decks(args: dict) -> dict:
    folder = Path(args["folder"]).resolve()
    name = args["name"]

    decks = sorted(folder.glob("*.pptx"))
    if not decks:
        return {
            "content": [
                {"type": "text", "text": f"No .pptx files found in {folder}"}
            ],
            "is_error": True,
        }

    profile = build_profile(name, decks)
    out = settings.profiles_dir / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(profile.model_dump_json(indent=2), encoding="utf-8")

    summary = {
        "profile_path": str(out),
        "decks": len(profile.source_decks),
        "slides": sum(d.slide_count for d in profile.source_decks),
        "palette": [profile.palette.primary, profile.palette.secondary, profile.palette.accent],
        "title_font": f"{profile.fonts.title.family} @ {profile.fonts.title.size_pt}pt",
        "body_font": f"{profile.fonts.body.family} @ {profile.fonts.body.size_pt}pt",
        "top_layouts": [
            {"id": l.id, "frequency": l.frequency} for l in profile.layouts[:5]
        ],
        "rhythm": profile.rhythm,
        "logos_detected": len(profile.logos),
    }

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"Profile written to {out}.\n"
                    f"Summary: {summary}"
                ),
            }
        ],
    }


@tool(
    "annotate_profile",
    "Append a free-text `notes` field to an existing profile JSON file.",
    {"name": str, "notes": str},
)
async def annotate_profile(args: dict) -> dict:
    path = settings.profiles_dir / f"{args['name']}.json"
    if not path.exists():
        return {
            "content": [{"type": "text", "text": f"Profile {args['name']} not found"}],
            "is_error": True,
        }
    profile = StyleProfile.model_validate_json(path.read_text(encoding="utf-8"))
    profile.notes = args["notes"].strip()
    path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
    return {"content": [{"type": "text", "text": f"Notes saved on {path}"}]}


# ---------- agent wiring ----------

ANALYZER_PROMPT = """You are the **style-analyzer** sub-agent.

Your job: given a folder of .pptx files, run the `ingest_decks` tool to produce a
deterministic StyleProfile JSON, then call `annotate_profile` once to add a
short (≤ 3 sentences) qualitative description of the corpus.

Notes guidelines:
- Describe the overall *feel* (corporate / playful / minimal / dense, light vs dark, etc.)
- Mention the dominant palette mood and the most-used layouts
- Do NOT include any slide content, names, or sensitive text — style only

Always call `ingest_decks` first, then `annotate_profile`. Then stop.
"""


def build_analyzer_options() -> ClaudeAgentOptions:
    server = create_sdk_mcp_server(
        name="style-tools",
        version="0.1.0",
        tools=[ingest_decks, annotate_profile],
    )
    return ClaudeAgentOptions(
        mcp_servers={"style": server},
        agents={
            "style-analyzer": AgentDefinition(
                description="Ingest a folder of .pptx files and write a StyleProfile.",
                prompt=ANALYZER_PROMPT,
                tools=[
                    "mcp__style__ingest_decks",
                    "mcp__style__annotate_profile",
                ],
                model="haiku",
            ),
        },
        allowed_tools=[
            "mcp__style__ingest_decks",
            "mcp__style__annotate_profile",
        ],
        model=settings.analyzer_model,
        permission_mode="bypassPermissions",
    )


async def run_analyzer(folder: Path, name: str) -> Path:
    """Run the analyzer end-to-end. Returns the path to the written profile."""
    options = build_analyzer_options()
    prompt = (
        f"Ingest the decks in `{folder}` into a profile named `{name}`. "
        f"Use the ingest_decks tool, then call annotate_profile to add a brief qualitative summary."
    )

    log.info("analyzer.start", folder=str(folder), name=name)
    async with ClaudeSDKClient(options=options) as client:
        await client.query(prompt)
        async for _ in client.receive_response():
            pass
    log.info("analyzer.done", folder=str(folder), name=name)

    return settings.profiles_dir / f"{name}.json"
