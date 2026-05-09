"""Best-effort thumbnail rendering: pptx → PDF → PNGs via LibreOffice if available.

If LibreOffice (`soffice`) isn't on PATH, returns an empty list and the rest
of the pipeline carries on. Phase 4 hardens this with a Docker fallback.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import structlog

log = structlog.get_logger()


def _find_soffice() -> str | None:
    """Locate LibreOffice's headless binary on Windows or POSIX."""
    for name in ("soffice", "soffice.exe", "libreoffice"):
        path = shutil.which(name)
        if path:
            return path
    # Common Windows install locations
    for candidate in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ):
        if Path(candidate).exists():
            return candidate
    return None


def render_thumbnails(pptx_path: Path, out_dir: Path, dpi: int = 110) -> list[Path]:
    soffice = _find_soffice()
    if not soffice:
        log.warning("thumbnails.skipped", reason="LibreOffice not found")
        return []

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / (pptx_path.stem + ".pdf")

    try:
        subprocess.run(
            [
                soffice,
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(out_dir),
                str(pptx_path),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
    except Exception as e:
        log.warning("thumbnails.pdf_failed", err=str(e))
        return []

    if not pdf_path.exists():
        return []

    try:
        from pdf2image import convert_from_path  # type: ignore

        images = convert_from_path(str(pdf_path), dpi=dpi)
    except Exception:
        # pdf2image not installed or poppler missing — try PyMuPDF as a soft fallback
        try:
            import fitz  # type: ignore
        except ImportError:
            log.warning("thumbnails.no_pdf_renderer")
            return []
        doc = fitz.open(str(pdf_path))
        out_paths = []
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            out = out_dir / f"slide-{i + 1:02d}.png"
            pix.save(str(out))
            out_paths.append(out)
        return out_paths

    out_paths: list[Path] = []
    for i, img in enumerate(images):
        out = out_dir / f"slide-{i + 1:02d}.png"
        img.save(str(out), "PNG")
        out_paths.append(out)
    return out_paths
