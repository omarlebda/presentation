"""CLI: ingest a folder of .pptx files into a named style profile.

Usage:
    uv run python -m src.cli.ingest --input knowledge-base --name default
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import structlog

from src.config import settings
from src.tools.extract_style import build_profile

log = structlog.get_logger()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, default=settings.knowledge_base_dir)
    p.add_argument("--name", type=str, default="default")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()

    decks = sorted(args.input.glob("*.pptx"))
    if not decks:
        raise SystemExit(f"No .pptx files found in {args.input}")

    log.info("ingesting", n_decks=len(decks), name=args.name)
    profile = build_profile(args.name, decks)

    out = args.out or (settings.profiles_dir / f"{args.name}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(profile.model_dump_json(indent=2), encoding="utf-8")

    print(f"Wrote profile: {out}")
    print(f"  decks       : {len(profile.source_decks)}")
    print(f"  slides      : {sum(d.slide_count for d in profile.source_decks)}")
    print(f"  palette     : {profile.palette.primary} / {profile.palette.secondary} / {profile.palette.accent}")
    print(f"  title font  : {profile.fonts.title.family} {profile.fonts.title.weight} @ {profile.fonts.title.size_pt}pt")
    print(f"  body font   : {profile.fonts.body.family} {profile.fonts.body.weight} @ {profile.fonts.body.size_pt}pt")
    print(f"  layouts     : {', '.join(f'{l.id}({l.frequency})' for l in profile.layouts[:5])}")
    print(f"  rhythm      : {' → '.join(profile.rhythm)}")
    print(f"  logos       : {len(profile.logos)}")


if __name__ == "__main__":
    main()
