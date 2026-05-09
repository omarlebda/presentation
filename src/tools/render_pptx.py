"""Render a DeckPlan into a .pptx, applying a StyleProfile.

Pragmatic v1 renderer: hand-laid layouts via python-pptx that pull palette,
fonts, and logo placement from the profile. Avoids "AI-tells" like centered
body text, default blue, accent lines under titles (per the official PPTX
Skill checklist).
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Emu, Inches, Pt

from src.schema import DeckPlan, Fonts, Palette, SlidePlan, StyleProfile


# 16:9 widescreen in EMU
SLIDE_W = Inches(13.33)
SLIDE_H = Inches(7.5)

# Sane font-size caps. Profile extraction can pick up outlier sizes from
# poster-style source decks (e.g., a giant stat number); cap before rendering.
TITLE_PT_RANGE = (24.0, 48.0)
BODY_PT_RANGE = (12.0, 22.0)
CAPTION_PT_RANGE = (9.0, 14.0)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _title_pt(profile_pt: float, bump: float = 0.0) -> float:
    return _clamp(profile_pt + bump, *TITLE_PT_RANGE)


def _body_pt(profile_pt: float, bump: float = 0.0) -> float:
    return _clamp(profile_pt + bump, *BODY_PT_RANGE)


def _hex_to_rgb(h: str) -> RGBColor:
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _luminance(h: str) -> float:
    h = h.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _readable_on(bg_hex: str, palette: Palette) -> str:
    """Pick a foreground from {white, near-black, primary} that has enough contrast."""
    bg_l = _luminance(bg_hex)
    return "#FFFFFF" if bg_l < 0.55 else "#111111"


def _set_text(
    tf,
    text: str,
    *,
    family: str,
    size_pt: float,
    bold: bool = False,
    color_hex: str = "#111111",
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    tf.word_wrap = True
    tf.margin_left = Emu(0)
    tf.margin_right = Emu(0)
    tf.margin_top = Emu(0)
    tf.margin_bottom = Emu(0)
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    for run in p.runs:
        run.font.name = family
        run.font.size = Pt(size_pt)
        run.font.bold = bold
        run.font.color.rgb = _hex_to_rgb(color_hex)


def _add_textbox(slide, left, top, width, height) -> object:
    return slide.shapes.add_textbox(left, top, width, height).text_frame


def _add_rect(slide, left, top, width, height, fill_hex: str):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = _hex_to_rgb(fill_hex)
    shape.line.fill.background()
    return shape


def _set_slide_bg(slide, hex_color: str) -> None:
    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = _hex_to_rgb(hex_color)


def _add_logo(slide, logo_path: Path | None, anchor: str | None) -> None:
    if not logo_path or not logo_path.exists():
        return
    margin = Inches(0.4)
    width = Inches(0.9)
    if anchor == "top-left":
        left, top = margin, margin
    elif anchor == "top-right":
        left, top = SLIDE_W - margin - width, margin
    elif anchor == "bottom-left":
        left, top = margin, SLIDE_H - margin - Inches(0.6)
    else:  # default bottom-right
        left, top = SLIDE_W - margin - width, SLIDE_H - margin - Inches(0.6)
    try:
        slide.shapes.add_picture(str(logo_path), left, top, width=width)
    except Exception:
        pass


# ---------- per-layout renderers ----------


def _render_title(slide, plan: SlidePlan, profile: StyleProfile) -> None:
    bg = profile.palette.primary
    _set_slide_bg(slide, bg)
    fg = _readable_on(bg, profile.palette)
    accent = profile.palette.accent

    # Decorative accent bar
    _add_rect(slide, Inches(1), Inches(2.2), Inches(0.15), Inches(2.2), accent)

    title_tf = _add_textbox(slide, Inches(1.5), Inches(2.2), Inches(11), Inches(2))
    _set_text(
        title_tf,
        plan.title or "Untitled",
        family=profile.fonts.title.family,
        size_pt=_title_pt(profile.fonts.title.size_pt, bump=8),
        bold=True,
        color_hex=fg,
    )

    if plan.subtitle:
        sub_tf = _add_textbox(slide, Inches(1.5), Inches(4.4), Inches(10), Inches(1))
        _set_text(
            sub_tf,
            plan.subtitle,
            family=profile.fonts.body.family,
            size_pt=_body_pt(profile.fonts.body.size_pt, bump=2),
            color_hex=fg,
        )


def _render_section(slide, plan: SlidePlan, profile: StyleProfile) -> None:
    bg = profile.palette.secondary
    _set_slide_bg(slide, bg)
    fg = _readable_on(bg, profile.palette)
    accent = profile.palette.primary

    _add_rect(slide, Inches(0), Inches(3.5), Inches(0.6), Inches(0.5), accent)

    title_tf = _add_textbox(slide, Inches(1), Inches(3.0), Inches(11.3), Inches(1.5))
    _set_text(
        title_tf,
        plan.title or "",
        family=profile.fonts.title.family,
        size_pt=_title_pt(profile.fonts.title.size_pt, bump=6),
        bold=True,
        color_hex=fg,
    )
    if plan.body:
        body_tf = _add_textbox(slide, Inches(1), Inches(4.4), Inches(11), Inches(1.6))
        _set_text(
            body_tf,
            plan.body,
            family=profile.fonts.body.family,
            size_pt=_body_pt(profile.fonts.body.size_pt),
            color_hex=fg,
        )


def _render_bullets(slide, plan: SlidePlan, profile: StyleProfile) -> None:
    _set_slide_bg(slide, "#FFFFFF")
    primary = profile.palette.primary
    body_color = profile.fonts.body.color or "#222222"

    # Title with side bar
    _add_rect(slide, Inches(0.6), Inches(0.65), Inches(0.1), Inches(0.55), primary)
    title_tf = _add_textbox(slide, Inches(0.85), Inches(0.55), Inches(11.5), Inches(0.85))
    _set_text(
        title_tf,
        plan.title or "",
        family=profile.fonts.title.family,
        size_pt=_title_pt(profile.fonts.title.size_pt),
        bold=True,
        color_hex=primary,
    )

    # Bullets
    body_tf = _add_textbox(slide, Inches(0.85), Inches(1.6), Inches(11.5), Inches(5.2))
    body_tf.word_wrap = True
    bullets = plan.bullets or ([plan.body] if plan.body else [])
    body_size = _body_pt(profile.fonts.body.size_pt, bump=2)
    for i, b in enumerate(bullets):
        p = body_tf.paragraphs[0] if i == 0 else body_tf.add_paragraph()
        p.text = f"•  {b}"
        p.alignment = PP_ALIGN.LEFT
        p.space_after = Pt(8)
        for run in p.runs:
            run.font.name = profile.fonts.body.family
            run.font.size = Pt(body_size)
            run.font.color.rgb = _hex_to_rgb(body_color)


def _render_two_column(slide, plan: SlidePlan, profile: StyleProfile) -> None:
    _set_slide_bg(slide, "#FFFFFF")
    primary = profile.palette.primary
    body_color = profile.fonts.body.color or "#222222"

    _add_rect(slide, Inches(0.6), Inches(0.65), Inches(0.1), Inches(0.55), primary)
    title_tf = _add_textbox(slide, Inches(0.85), Inches(0.55), Inches(11.5), Inches(0.85))
    _set_text(
        title_tf,
        plan.title or "",
        family=profile.fonts.title.family,
        size_pt=_title_pt(profile.fonts.title.size_pt),
        bold=True,
        color_hex=primary,
    )

    bullets = plan.bullets or []
    half = (len(bullets) + 1) // 2
    left_col = bullets[:half]
    right_col = bullets[half:]
    body_size = _body_pt(profile.fonts.body.size_pt, bump=2)

    def _col(items: list[str], left: float):
        if not items:
            return
        tf = _add_textbox(slide, Inches(left), Inches(1.6), Inches(5.7), Inches(5.2))
        tf.word_wrap = True
        for i, b in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f"•  {b}"
            p.space_after = Pt(8)
            for run in p.runs:
                run.font.name = profile.fonts.body.family
                run.font.size = Pt(body_size)
                run.font.color.rgb = _hex_to_rgb(body_color)

    _col(left_col, 0.85)
    _col(right_col, 7.0)


def _render_stat_callout(slide, plan: SlidePlan, profile: StyleProfile) -> None:
    bg = profile.palette.primary
    _set_slide_bg(slide, bg)
    fg = _readable_on(bg, profile.palette)
    accent = profile.palette.accent

    if plan.title:
        title_tf = _add_textbox(slide, Inches(1), Inches(0.7), Inches(11), Inches(0.8))
        _set_text(
            title_tf,
            plan.title,
            family=profile.fonts.body.family,
            size_pt=_body_pt(profile.fonts.body.size_pt, bump=2),
            color_hex=fg,
        )

    stat_tf = _add_textbox(slide, Inches(1), Inches(2.3), Inches(11.3), Inches(2.8))
    _set_text(
        stat_tf,
        plan.stat_value or "—",
        family=profile.fonts.title.family,
        size_pt=120,  # stat callouts are intentionally huge
        bold=True,
        color_hex=accent,
        align=PP_ALIGN.LEFT,
    )

    if plan.stat_label:
        label_tf = _add_textbox(slide, Inches(1), Inches(5.4), Inches(11.3), Inches(1))
        _set_text(
            label_tf,
            plan.stat_label,
            family=profile.fonts.body.family,
            size_pt=_body_pt(profile.fonts.body.size_pt, bump=4),
            color_hex=fg,
        )


def _render_quote(slide, plan: SlidePlan, profile: StyleProfile) -> None:
    _set_slide_bg(slide, "#FFFFFF")
    accent = profile.palette.accent
    primary = profile.palette.primary
    _add_rect(slide, Inches(1), Inches(2.3), Inches(0.15), Inches(2.2), accent)
    body_tf = _add_textbox(slide, Inches(1.5), Inches(2.3), Inches(10.5), Inches(2.8))
    _set_text(
        body_tf,
        f"“{plan.body or plan.title or ''}”",
        family=profile.fonts.title.family,
        size_pt=_title_pt(profile.fonts.title.size_pt, bump=2),
        color_hex=primary,
    )
    if plan.subtitle:
        sub_tf = _add_textbox(slide, Inches(1.5), Inches(5.2), Inches(10.5), Inches(0.8))
        _set_text(
            sub_tf,
            f"— {plan.subtitle}",
            family=profile.fonts.body.family,
            size_pt=_body_pt(profile.fonts.body.size_pt),
            color_hex="#666666",
        )


def _render_image_left(slide, plan: SlidePlan, profile: StyleProfile) -> None:
    _set_slide_bg(slide, "#FFFFFF")
    primary = profile.palette.primary

    # Image area on the left half (placeholder if no image)
    img_left = Inches(0.5)
    img_top = Inches(1.1)
    img_w = Inches(5.8)
    img_h = Inches(5.5)

    placed = False
    if plan.image_path:
        p = Path(plan.image_path)
        if p.exists():
            try:
                slide.shapes.add_picture(str(p), img_left, img_top, width=img_w, height=img_h)
                placed = True
            except Exception:
                pass
    if not placed:
        _add_rect(slide, img_left, img_top, img_w, img_h, profile.palette.secondary)

    # Title + bullets on the right column (narrower, so cap the title smaller
    # and give it room to wrap to two lines without overlapping the body).
    body_color = profile.fonts.body.color or "#222222"
    _add_rect(slide, Inches(6.7), Inches(0.65), Inches(0.1), Inches(1.0), primary)
    title_tf = _add_textbox(slide, Inches(6.95), Inches(0.55), Inches(6.2), Inches(1.7))
    title_tf.word_wrap = True
    _set_text(
        title_tf,
        plan.title or "",
        family=profile.fonts.title.family,
        size_pt=min(_title_pt(profile.fonts.title.size_pt), 28.0),
        bold=True,
        color_hex=primary,
    )
    body_tf = _add_textbox(slide, Inches(6.95), Inches(2.4), Inches(6.2), Inches(4.4))
    body_tf.word_wrap = True
    bullets = plan.bullets or ([plan.body] if plan.body else [])
    body_size = _body_pt(profile.fonts.body.size_pt, bump=2)
    for i, b in enumerate(bullets):
        p = body_tf.paragraphs[0] if i == 0 else body_tf.add_paragraph()
        p.text = f"•  {b}"
        p.space_after = Pt(8)
        for run in p.runs:
            run.font.name = profile.fonts.body.family
            run.font.size = Pt(body_size)
            run.font.color.rgb = _hex_to_rgb(body_color)


def _render_closing_cta(slide, plan: SlidePlan, profile: StyleProfile) -> None:
    bg = profile.palette.primary
    _set_slide_bg(slide, bg)
    fg = _readable_on(bg, profile.palette)
    accent = profile.palette.accent

    title_tf = _add_textbox(slide, Inches(1), Inches(2.6), Inches(11.3), Inches(1.6))
    _set_text(
        title_tf,
        plan.title or "Thank you",
        family=profile.fonts.title.family,
        size_pt=_title_pt(profile.fonts.title.size_pt, bump=12),
        bold=True,
        color_hex=fg,
    )

    if plan.body:
        sub_tf = _add_textbox(slide, Inches(1), Inches(4.2), Inches(11.3), Inches(1))
        _set_text(
            sub_tf,
            plan.body,
            family=profile.fonts.body.family,
            size_pt=_body_pt(profile.fonts.body.size_pt, bump=2),
            color_hex=accent,
        )


_RENDERERS = {
    "title": _render_title,
    "section": _render_section,
    "agenda": _render_bullets,
    "two_column": _render_two_column,
    "image_left": _render_image_left,
    "image_right": _render_image_left,  # alias for v1
    "stat_callout": _render_stat_callout,
    "bullets": _render_bullets,
    "quote": _render_quote,
    "closing_cta": _render_closing_cta,
    "other": _render_bullets,
}


# ---------- public entrypoint ----------


def render_deck(plan: DeckPlan, profile: StyleProfile, output_path: Path) -> Path:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    # Use blank master layout for full control
    blank_layout = prs.slide_layouts[6]

    # Resolve a logo image path if profile has one and an asset is on disk.
    # v1: we don't extract the actual image bytes during ingestion, so we look
    # for a user-provided assets/logo.* file as the fallback.
    from src.config import settings

    logo_path: Path | None = None
    for ext in ("png", "jpg", "jpeg", "svg"):
        candidate = settings.assets_dir / f"logo.{ext}"
        if candidate.exists():
            logo_path = candidate
            break

    logo_anchor = profile.logos[0].anchor if profile.logos else "bottom-right"

    for sp in plan.slides:
        slide = prs.slides.add_slide(blank_layout)
        renderer = _RENDERERS.get(sp.layout, _render_bullets)
        renderer(slide, sp, profile)
        if sp.layout not in ("title", "closing_cta"):
            _add_logo(slide, logo_path, logo_anchor)

        if sp.notes:
            slide.notes_slide.notes_text_frame.text = sp.notes

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    return output_path
