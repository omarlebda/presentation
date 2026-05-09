"""Smoke test: render a hand-crafted DeckPlan against a synthetic profile."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation

from src.schema import (
    DeckPlan,
    Fonts,
    FontRole,
    LayoutFrequency,
    Palette,
    SlidePlan,
    StyleProfile,
)
from src.tools.render_pptx import render_deck


def _profile() -> StyleProfile:
    return StyleProfile(
        name="test",
        palette=Palette(
            primary="#1E2761",
            secondary="#CADCFC",
            accent="#F96167",
            neutrals=["#F5F5F5"],
            full=["#1E2761", "#CADCFC", "#F96167", "#F5F5F5"],
        ),
        fonts=Fonts(
            title=FontRole(family="Montserrat", weight=700, size_pt=32),
            body=FontRole(family="Open Sans", weight=400, size_pt=18),
        ),
        layouts=[
            LayoutFrequency(id="bullets", frequency=0.5),
            LayoutFrequency(id="two_column", frequency=0.3),
        ],
        rhythm=["title", "bullets", "stat_callout", "closing_cta"],
    )


def _plan() -> DeckPlan:
    return DeckPlan(
        title="Acme Q2",
        audience="board",
        slides=[
            SlidePlan(
                layout="title",
                title="Acme Q2 Update",
                subtitle="Revenue, churn, roadmap",
            ),
            SlidePlan(
                layout="bullets",
                title="Highlights",
                bullets=[
                    "Revenue +18% QoQ",
                    "Logo retention at 96%",
                    "Two new enterprise wins",
                    "Series B closed",
                ],
            ),
            SlidePlan(
                layout="two_column",
                title="What worked vs what didn't",
                bullets=[
                    "Inbound from launch",
                    "Pricing experiment B",
                    "Sales-led mid-market",
                    "Outbound to Fortune 500",
                    "Self-serve onboarding",
                    "Partner channel",
                ],
            ),
            SlidePlan(
                layout="stat_callout",
                title="Net revenue retention",
                stat_value="128%",
                stat_label="Q2 2026, up from 117% in Q1",
            ),
            SlidePlan(
                layout="quote",
                body="The platform paid for itself in the first month.",
                subtitle="VP Engineering, Globex",
            ),
            SlidePlan(
                layout="closing_cta",
                title="Questions?",
                body="Slack #acme-q2 — recordings posted tomorrow.",
            ),
        ],
    )


def test_render_smoke(tmp_path: Path) -> None:
    out = tmp_path / "deck.pptx"
    render_deck(_plan(), _profile(), out)
    assert out.exists()
    prs = Presentation(str(out))
    assert len(prs.slides) == 6
