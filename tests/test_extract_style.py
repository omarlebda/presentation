"""Smoke test: build a synthetic .pptx and verify extract_style returns a sane profile."""

from __future__ import annotations

from pathlib import Path

import pytest
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

from src.tools.extract_style import build_profile


def _make_synthetic_deck(path: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.33)
    prs.slide_height = Inches(7.5)

    # Slide 1 — title
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "Acme Q2 Update"
    for run in s.shapes.title.text_frame.paragraphs[0].runs:
        run.font.name = "Montserrat"
        run.font.size = Pt(40)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0x1E, 0x27, 0x61)

    # Slides 2-4 — bullets
    for i in range(3):
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = f"Section {i + 1}"
        for run in s.shapes.title.text_frame.paragraphs[0].runs:
            run.font.name = "Montserrat"
            run.font.size = Pt(28)
            run.font.color.rgb = RGBColor(0x1E, 0x27, 0x61)
        body = s.placeholders[1]
        tf = body.text_frame
        tf.text = "First bullet point on this slide"
        for j in range(3):
            p = tf.add_paragraph()
            p.text = f"Bullet {j + 2} with some additional context"
            for run in p.runs:
                run.font.name = "Open Sans"
                run.font.size = Pt(18)
                run.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        for run in tf.paragraphs[0].runs:
            run.font.name = "Open Sans"
            run.font.size = Pt(18)
            run.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

    # Slide 5 — closing
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "Thank you"
    for run in s.shapes.title.text_frame.paragraphs[0].runs:
        run.font.name = "Montserrat"
        run.font.size = Pt(48)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0x40, 0x8E, 0xC6)

    prs.save(str(path))


def test_build_profile_smoke(tmp_path: Path) -> None:
    deck = tmp_path / "synthetic.pptx"
    _make_synthetic_deck(deck)

    profile = build_profile("test", [deck])

    assert profile.name == "test"
    assert len(profile.source_decks) == 1
    assert profile.source_decks[0].slide_count == 5

    # Palette has at least the primary navy
    assert profile.palette.primary.startswith("#")
    assert len(profile.palette.full) >= 1

    # Fonts resolved to Montserrat / Open Sans
    families = {profile.fonts.title.family, profile.fonts.body.family}
    assert "Montserrat" in families or "Open Sans" in families

    # Layouts include at least one classification
    assert len(profile.layouts) >= 1
    assert profile.rhythm  # non-empty


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
