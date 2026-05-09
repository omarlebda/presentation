"""Smoke test: verify the thumbnail pipeline (LibreOffice → PDF → PNGs).

Skips cleanly if LibreOffice isn't installed on this machine — that is the
expected behavior of `render_thumbnails`. When it IS installed, we expect
one PNG per slide.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.tools.render_pptx import render_deck
from src.tools.thumbnails import _find_soffice, render_thumbnails
from tests.test_render_pptx import _plan, _profile


def test_thumbnails_smoke(tmp_path: Path) -> None:
    if _find_soffice() is None:
        pytest.skip("LibreOffice not installed on this machine")

    deck = tmp_path / "deck.pptx"
    render_deck(_plan(), _profile(), deck)
    assert deck.exists()

    out_dir = tmp_path / "thumbs"
    thumbs = render_thumbnails(deck, out_dir)
    assert len(thumbs) == 6
    for p in thumbs:
        assert p.exists()
        assert p.stat().st_size > 0
        assert p.suffix == ".png"
