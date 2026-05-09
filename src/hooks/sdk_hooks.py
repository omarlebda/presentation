"""Bind the deterministic plan validator to the Claude Agent SDK as
PreToolUse + PostToolUse hooks on the `render_deck` MCP tool.

Two modes:

- **advisory** (default): hook returns `allow` with the *repaired* plan as
  `updatedInput`. The LLM never sees the violations directly; they're recorded
  on the run log and surfaced in the UI. The deck always renders.
- **strict**: hook returns `deny` if any warning/error-level violations are
  produced. The LLM gets a structured reason explaining what to fix and
  re-plans. Capped at `max_retries` denies; after that the hook lets the deck
  render anyway (auto-repaired) so the user always gets *something* back, with
  the run log marking it `failed`.
"""

from __future__ import annotations

from typing import Any, Callable

from claude_agent_sdk import HookMatcher
from claude_agent_sdk.types import (
    HookContext,
    PostToolUseHookInput,
    PreToolUseHookInput,
)

from src.hooks.validator import StyleGuideRules, validate_plan
from src.schema import HookEvent, HookMode, RunLog, StyleProfile, ValidationResult

RENDER_TOOL = "mcp__gen__render_deck"


def _violations_summary(res: ValidationResult) -> str:
    if not res.violations:
        return "no violations"
    lines = []
    for v in res.violations[:8]:
        target = f"slide {v.slide_index}" if v.slide_index is not None else "deck"
        lines.append(f"- [{v.severity}] {v.code} on {target}: {v.message}")
    if len(res.violations) > 8:
        lines.append(f"... and {len(res.violations) - 8} more")
    return "\n".join(lines)


def _significant(res: ValidationResult) -> bool:
    return any(v.severity in ("warning", "error") for v in res.violations)


def build_hooks(
    *,
    profile: StyleProfile,
    rules: StyleGuideRules,
    mode: HookMode,
    run_log: RunLog,
    max_retries: int = 3,
) -> dict[str, list[HookMatcher]]:
    """Returns a mapping suitable for ClaudeAgentOptions.hooks=..."""

    deny_count = {"n": 0}

    async def pre_tool_use(
        input: PreToolUseHookInput | Any,
        tool_use_id: str | None,
        context: HookContext,
    ) -> dict[str, Any]:
        if input.get("tool_name") != RENDER_TOOL:
            return {}

        tool_input = input.get("tool_input") or {}
        plan_dict = tool_input.get("plan") or {}

        res = validate_plan(plan_dict, profile, rules)

        # Strict mode: deny on warnings/errors until the retry budget is spent
        if mode == "strict" and _significant(res) and deny_count["n"] < max_retries:
            deny_count["n"] += 1
            run_log.events.append(
                HookEvent(
                    phase="pre",
                    tool=RENDER_TOOL,
                    mode=mode,
                    decision="deny",
                    violations=res.violations,
                )
            )
            run_log.retries = deny_count["n"]
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": (
                        "Plan rejected by style enforcement (strict mode). "
                        f"Retry {deny_count['n']}/{max_retries}.\n"
                        + _violations_summary(res)
                        + "\n\nRevise the plan to address every issue and call render_deck again."
                    ),
                }
            }

        # Advisory mode (or strict-with-budget-spent): pass through with the
        # repaired plan substituted in.
        decision = "repair" if res.violations else "allow"
        run_log.events.append(
            HookEvent(
                phase="pre",
                tool=RENDER_TOOL,
                mode=mode,
                decision=decision,
                violations=res.violations,
            )
        )

        if not res.violations:
            return {}

        # Substitute the repaired plan
        new_input = dict(tool_input)
        new_input["plan"] = res.repaired_plan
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "allow",
                "permissionDecisionReason": (
                    f"Plan auto-repaired ({len(res.violations)} adjustments)."
                ),
                "updatedInput": new_input,
            }
        }

    async def post_tool_use(
        input: PostToolUseHookInput | Any,
        tool_use_id: str | None,
        context: HookContext,
    ) -> dict[str, Any]:
        if input.get("tool_name") != RENDER_TOOL:
            return {}

        # We don't re-run validation here — just log that the call completed.
        run_log.events.append(
            HookEvent(
                phase="post",
                tool=RENDER_TOOL,
                mode=mode,
                decision="allow",
                violations=[],
            )
        )
        return {}

    return {
        "PreToolUse": [HookMatcher(matcher=RENDER_TOOL, hooks=[pre_tool_use])],
        "PostToolUse": [HookMatcher(matcher=RENDER_TOOL, hooks=[post_tool_use])],
    }
