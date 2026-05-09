"""style-guide.md loader/writer."""

from __future__ import annotations

from pathlib import Path

from src.config import REPO_ROOT

STYLE_GUIDE_PATH = REPO_ROOT / "style-guide.md"

DEFAULT_GUIDE = """# Style guide

Add free-form rules the generator must obey. They override anything inferred from the corpus.
"""


def read_style_guide() -> str:
    if not STYLE_GUIDE_PATH.exists():
        STYLE_GUIDE_PATH.write_text(DEFAULT_GUIDE, encoding="utf-8")
    return STYLE_GUIDE_PATH.read_text(encoding="utf-8")


def write_style_guide(content: str) -> None:
    STYLE_GUIDE_PATH.write_text(content, encoding="utf-8")
