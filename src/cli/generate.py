"""CLI: generate a deck using the LLM-driven generator.

Usage:
    uv run python -m src.cli.generate --topic "Q2 Update" --slides 10 --profile default

Requires ANTHROPIC_API_KEY in environment (or .env).
"""

from __future__ import annotations

import argparse
import asyncio

from src.subagents.generator import run_generator


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--topic", required=True)
    p.add_argument("--audience", default=None)
    p.add_argument("--slides", type=int, default=10)
    p.add_argument("--profile", default="default")
    p.add_argument("--outline", default=None)
    p.add_argument("--name", default=None, help="Output stem; defaults to deck-<timestamp>")
    p.add_argument("--mode", choices=["advisory", "strict"], default="advisory")
    p.add_argument("--max-retries", type=int, default=3)
    args = p.parse_args()

    out, run_log = asyncio.run(
        run_generator(
            topic=args.topic,
            audience=args.audience,
            slide_count=args.slides,
            profile_name=args.profile,
            outline=args.outline,
            output_name=args.name,
            mode=args.mode,
            max_retries=args.max_retries,
        )
    )
    print(f"Wrote: {out}")
    print(f"Status: {run_log.final_status}  retries={run_log.retries}  events={len(run_log.events)}")
    if run_log.events:
        v_total = sum(len(e.violations) for e in run_log.events)
        print(f"Violations: {v_total}")


if __name__ == "__main__":
    main()
