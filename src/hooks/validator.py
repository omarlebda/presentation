"""Deterministic plan validator + repairer.

Inputs:
- The DeckPlan dict the LLM produced
- The StyleProfile to validate against
- A `StyleGuideRules` struct distilled from style-guide.md

Outputs a `ValidationResult` with:
- `repaired_plan`: a copy of the plan with auto-fixes applied (layout remaps,
  bullet truncation, image nulled, structural slides added).
- `violations`: every change with severity + before/after for the run log.
"""

from __future__ import annotations

import re
from pathlib import Path

from src.config import settings
from src.schema import (
    LayoutId,
    StyleProfile,
    ValidationResult,
    Violation,
)

# Allowed layout vocabulary (matches schema.LayoutId)
ALL_LAYOUTS: list[LayoutId] = [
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
]

# Default closeness rules — used if a layout isn't in the profile
LAYOUT_FALLBACK: dict[str, LayoutId] = {
    "title": "title",
    "section": "section",
    "agenda": "bullets",
    "two_column": "bullets",
    "image_left": "bullets",
    "image_right": "image_left",
    "stat_callout": "bullets",
    "bullets": "bullets",
    "quote": "section",
    "closing_cta": "closing_cta",
    "other": "bullets",
}


# --------- Style-guide rule extraction ---------


class StyleGuideRules:
    """Tiny rule extractor that reads quantitative directives out of style-guide.md.

    We deliberately keep this narrow — only the rules we can enforce
    deterministically. Free-form voice rules ("no synergy") are handed to the
    LLM via the system prompt instead.
    """

    def __init__(
        self,
        max_bullets_per_slide: int = 5,
        require_title_first: bool = True,
        require_closing_last: bool = True,
        forbid_thank_you_only_closing: bool = True,
    ) -> None:
        self.max_bullets_per_slide = max_bullets_per_slide
        self.require_title_first = require_title_first
        self.require_closing_last = require_closing_last
        self.forbid_thank_you_only_closing = forbid_thank_you_only_closing

    @classmethod
    def from_markdown(cls, md: str) -> "StyleGuideRules":
        rules = cls()
        # "no more than N bullets per slide"
        m = re.search(r"no more than (\d+)\s+bullets?", md, re.I)
        if m:
            rules.max_bullets_per_slide = int(m.group(1))
        m = re.search(r"max(?:imum)?\s+(\d+)\s+bullets?", md, re.I)
        if m:
            rules.max_bullets_per_slide = int(m.group(1))
        # "Open with ... agenda" doesn't change require_title_first; agendas are
        # currently handled as the second slide if present.
        if re.search(r"never (a generic )?\"?thank ?you\"?", md, re.I):
            rules.forbid_thank_you_only_closing = True
        return rules


# --------- Validation core ---------


def _approved_layouts(profile: StyleProfile) -> set[LayoutId]:
    """Layouts the profile saw at least once. Always includes the structural
    layouts we need to be able to emit a coherent deck."""
    learned = {l.id for l in profile.layouts}
    learned.update({"title", "closing_cta"})  # always allowed; deck needs them
    return learned


def _remap_layout(layout: str, approved: set[LayoutId]) -> tuple[LayoutId, bool]:
    if layout in approved:
        return layout, False  # type: ignore[return-value]
    fallback = LAYOUT_FALLBACK.get(layout, "bullets")
    if fallback in approved:
        return fallback, True
    # last resort: bullets, then title
    for cand in ("bullets", "section", "title"):
        if cand in approved:
            return cand, True  # type: ignore[return-value]
    return "bullets", True


def _image_exists(path_str: str | None) -> bool:
    if not path_str:
        return False
    p = Path(path_str)
    if p.is_absolute() and p.exists():
        return True
    for root in (settings.assets_dir, settings.knowledge_base_dir, Path.cwd()):
        if (root / p).exists():
            return True
    return False


def validate_plan(
    plan: dict,
    profile: StyleProfile,
    rules: StyleGuideRules,
) -> ValidationResult:
    """Validate + repair. Never raises — caller decides whether to deny."""
    violations: list[Violation] = []
    approved = _approved_layouts(profile)

    repaired = {**plan}
    slides = list(repaired.get("slides", []) or [])
    if not slides:
        violations.append(
            Violation(
                code="empty_deck",
                severity="error",
                message="Plan has no slides",
            )
        )
        return ValidationResult(ok=False, repaired_plan=repaired, violations=violations)

    new_slides: list[dict] = []

    # Walk each slide and repair in place
    for i, raw in enumerate(slides):
        s = dict(raw or {})
        layout = s.get("layout") or "bullets"

        # 1) layout in approved set
        new_layout, remapped = _remap_layout(layout, approved)
        if remapped:
            violations.append(
                Violation(
                    code="layout_not_in_profile",
                    severity="warning",
                    slide_index=i,
                    field="layout",
                    before=layout,
                    after=new_layout,
                    message=f"Slide {i} used layout `{layout}` which isn't in this profile; remapped to `{new_layout}`.",
                    repaired=True,
                )
            )
            s["layout"] = new_layout

        # 2) bullet count cap
        bullets = s.get("bullets") or []
        if isinstance(bullets, list) and len(bullets) > rules.max_bullets_per_slide:
            violations.append(
                Violation(
                    code="too_many_bullets",
                    severity="warning",
                    slide_index=i,
                    field="bullets",
                    before=len(bullets),
                    after=rules.max_bullets_per_slide,
                    message=(
                        f"Slide {i} had {len(bullets)} bullets, capped at "
                        f"{rules.max_bullets_per_slide}. Trimmed."
                    ),
                    repaired=True,
                )
            )
            s["bullets"] = bullets[: rules.max_bullets_per_slide]

        # 3) image_path existence
        img = s.get("image_path")
        if img and not _image_exists(img):
            violations.append(
                Violation(
                    code="missing_image",
                    severity="info",
                    slide_index=i,
                    field="image_path",
                    before=img,
                    after=None,
                    message=f"Slide {i}: image_path `{img}` not found; cleared.",
                    repaired=True,
                )
            )
            s["image_path"] = None

        new_slides.append(s)

    repaired["slides"] = new_slides

    # 4) Structural: first slide must be `title`
    if rules.require_title_first and new_slides[0].get("layout") != "title":
        title_text = repaired.get("title") or new_slides[0].get("title") or "Untitled"
        new_slides.insert(
            0,
            {
                "layout": "title",
                "title": title_text,
                "subtitle": new_slides[0].get("subtitle"),
            },
        )
        violations.append(
            Violation(
                code="missing_title_slide",
                severity="warning",
                slide_index=0,
                field="layout",
                before=None,
                after="title",
                message="Deck did not open with a title slide; one was prepended.",
                repaired=True,
            )
        )
        repaired["slides"] = new_slides

    # 5) Structural: last slide must be `closing_cta`
    if rules.require_closing_last and new_slides[-1].get("layout") != "closing_cta":
        new_slides.append(
            {
                "layout": "closing_cta",
                "title": "Next steps",
                "body": "What we're asking for and what we'll do next.",
            }
        )
        violations.append(
            Violation(
                code="missing_closing_slide",
                severity="warning",
                slide_index=len(new_slides) - 1,
                field="layout",
                before=None,
                after="closing_cta",
                message="Deck did not end with a closing slide; one was appended.",
                repaired=True,
            )
        )
        repaired["slides"] = new_slides

    # 6) Generic "Thank you" closer
    if rules.forbid_thank_you_only_closing:
        last = new_slides[-1]
        title = (last.get("title") or "").strip().lower()
        if title in {"thank you", "thanks", "thank-you"} and not (last.get("body") or "").strip():
            violations.append(
                Violation(
                    code="thank_you_only_closing",
                    severity="info",
                    slide_index=len(new_slides) - 1,
                    field="title",
                    before=last.get("title"),
                    after="Next steps",
                    message="Generic Thank-You closer replaced with Next-Steps prompt.",
                    repaired=True,
                )
            )
            last["title"] = "Next steps"
            last["body"] = last.get("body") or "Decision needed: see notes below."

    has_errors = any(v.severity == "error" for v in violations)
    return ValidationResult(
        ok=not has_errors,
        repaired_plan=repaired,
        violations=violations,
    )
