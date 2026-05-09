"""Extract a structured style profile from a folder of .pptx files.

The output is deterministic: same corpus → same profile JSON. We deliberately
collect *style* (palette, fonts, layouts, rhythm, logos) — never slide text.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path
from typing import Iterable

import numpy as np
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu
from sklearn.cluster import KMeans

from src.schema import (
    DeckSummary,
    Fonts,
    FontRole,
    LayoutFrequency,
    LayoutId,
    LogoFingerprint,
    Palette,
    StyleProfile,
)


# ---------- raw feature extraction ----------

EMU_PER_INCH = 914400


def _emu_to_pct(emu: int | None, slide_emu: int) -> float | None:
    if emu is None or slide_emu == 0:
        return None
    return round(emu / slide_emu, 4)


def _hex_from_rgb(rgb) -> str | None:
    """python-pptx's RGBColor stringifies to 6 hex chars; theme colors raise."""
    try:
        return f"#{str(rgb).upper()}"
    except Exception:
        return None


def _shape_fill_color(shape) -> str | None:
    try:
        if shape.fill.type is None:
            return None
        fc = shape.fill.fore_color
        return _hex_from_rgb(fc.rgb)
    except Exception:
        return None


def _run_color(run) -> str | None:
    try:
        return _hex_from_rgb(run.font.color.rgb)
    except Exception:
        return None


def _font_size_pt(run) -> float | None:
    sz = run.font.size
    if sz is None:
        return None
    return sz.pt


def _classify_layout(slide, slide_w: int, slide_h: int) -> LayoutId:
    """Heuristic layout classifier based on shape composition."""
    n_text = 0
    n_pictures = 0
    biggest_text_area_ratio = 0.0
    biggest_text_y_ratio = 1.0
    text_lengths: list[int] = []
    title_text_len = 0

    slide_area = max(slide_w * slide_h, 1)

    for shape in slide.shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            n_pictures += 1
            continue
        if not getattr(shape, "has_text_frame", False):
            continue
        text = shape.text_frame.text.strip()
        if not text:
            continue
        n_text += 1
        text_lengths.append(len(text))

        try:
            area = (shape.width or 0) * (shape.height or 0)
            ratio = area / slide_area
            if ratio > biggest_text_area_ratio:
                biggest_text_area_ratio = ratio
            y_ratio = (shape.top or 0) / max(slide_h, 1)
            biggest_text_y_ratio = min(biggest_text_y_ratio, y_ratio)
        except Exception:
            pass

        if shape.is_placeholder:
            try:
                ph_type = shape.placeholder_format.type
                if ph_type is not None and "TITLE" in str(ph_type):
                    title_text_len = max(title_text_len, len(text))
            except Exception:
                pass

    total_text = sum(text_lengths)

    # very little text + dominant short title centered → title slide
    if n_text <= 2 and total_text < 80 and n_pictures <= 1 and title_text_len > 0:
        return "title"

    # short title + no body → section divider
    if n_text == 1 and 0 < total_text <= 40 and n_pictures == 0:
        return "section"

    # one picture + one text block → image slide
    if n_pictures == 1 and n_text in (1, 2):
        return "image_left"  # left/right disambiguation requires x-position; v1 collapses

    if n_pictures >= 2:
        return "image_left"

    # multiple text blocks of similar size → two-column
    if n_text >= 3 and total_text > 60:
        sorted_lens = sorted(text_lengths, reverse=True)
        if len(sorted_lens) >= 2 and sorted_lens[1] / max(sorted_lens[0], 1) > 0.4:
            return "two_column"

    # big number / short standout → stat callout
    if n_text in (1, 2) and total_text < 30:
        return "stat_callout"

    # agenda-ish: many short bullets, no images
    if n_text >= 4 and n_pictures == 0:
        return "bullets"

    # default
    return "bullets"


def _picture_hash(shape) -> tuple[str, float | None] | None:
    try:
        blob = shape.image.blob
        h = hashlib.sha1(blob).hexdigest()[:16]
        # rough size as % of slide diagonal
        return h, None
    except Exception:
        return None


def _picture_anchor(shape, slide_w: int, slide_h: int) -> str | None:
    try:
        cx = (shape.left or 0) + (shape.width or 0) / 2
        cy = (shape.top or 0) + (shape.height or 0) / 2
        x_frac = cx / max(slide_w, 1)
        y_frac = cy / max(slide_h, 1)
        if y_frac < 0.5:
            return "top-left" if x_frac < 0.5 else "top-right"
        return "bottom-left" if x_frac < 0.5 else "bottom-right"
    except Exception:
        return None


def extract_deck_features(path: Path) -> dict:
    """Return raw per-deck features. Aggregation happens in build_profile()."""
    prs = Presentation(str(path))
    slide_w = prs.slide_width or EMU_PER_INCH * 13.33
    slide_h = prs.slide_height or EMU_PER_INCH * 7.5

    colors: Counter = Counter()
    font_samples: list[dict] = []  # each: {family, size_pt, weight, color, area}
    layout_seq: list[LayoutId] = []
    images: dict[str, dict] = {}  # hash → {count, anchors[], sizes[]}

    for slide in prs.slides:
        layout_seq.append(_classify_layout(slide, slide_w, slide_h))

        for shape in slide.shapes:
            fill = _shape_fill_color(shape)
            if fill:
                colors[fill] += 1

            if getattr(shape, "has_text_frame", False):
                area = (shape.width or 0) * (shape.height or 0)
                for para in shape.text_frame.paragraphs:
                    for run in para.runs:
                        size = _font_size_pt(run)
                        family = run.font.name
                        if not family or size is None:
                            continue
                        weight = 700 if run.font.bold else 400
                        c = _run_color(run)
                        if c:
                            colors[c] += 1
                        font_samples.append({
                            "family": family,
                            "size_pt": float(size),
                            "weight": weight,
                            "color": c,
                            "area": int(area),
                        })

            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                ph = _picture_hash(shape)
                if ph:
                    h, _ = ph
                    info = images.setdefault(h, {"count": 0, "anchors": [], "sizes": []})
                    info["count"] += 1
                    a = _picture_anchor(shape, slide_w, slide_h)
                    if a:
                        info["anchors"].append(a)
                    sz = _emu_to_pct(shape.width, slide_w)
                    if sz:
                        info["sizes"].append(sz * 100)

    return {
        "path": str(path),
        "slide_count": len(prs.slides),
        "slide_w": slide_w,
        "slide_h": slide_h,
        "colors": colors,
        "font_samples": font_samples,
        "layout_seq": layout_seq,
        "images": images,
    }


# ---------- aggregation ----------


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _cluster_palette(weighted: Counter, k: int = 6) -> Palette:
    """KMeans-cluster RGB colors weighted by frequency. Return top-k palette."""
    if not weighted:
        return Palette(primary="#1E2761", secondary="#CADCFC", accent="#FFFFFF", full=[])

    pixels = []
    weights = []
    for hex_color, count in weighted.items():
        try:
            rgb = _hex_to_rgb(hex_color)
        except Exception:
            continue
        pixels.append(rgb)
        weights.append(count)

    if not pixels:
        return Palette(primary="#1E2761", secondary="#CADCFC", accent="#FFFFFF", full=[])

    arr = np.array(pixels, dtype=float)
    w = np.array(weights, dtype=float)
    n_clusters = min(k, len(pixels))

    if n_clusters == 1:
        rgb = arr[0].astype(int)
        hex_c = f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
        return Palette(primary=hex_c, secondary=hex_c, accent=hex_c, full=[hex_c])

    km = KMeans(n_clusters=n_clusters, n_init=10, random_state=42)
    km.fit(arr, sample_weight=w)
    centers = km.cluster_centers_

    # weight per cluster = sum of sample weights assigned to it
    cluster_weights = np.zeros(n_clusters)
    for label, weight in zip(km.labels_, w):
        cluster_weights[label] += weight
    order = np.argsort(-cluster_weights)

    ordered_hex = []
    for idx in order:
        rgb = centers[idx].astype(int).clip(0, 255)
        ordered_hex.append(f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}")

    # split into chromatic vs neutral (neutrals = low saturation)
    def _is_neutral(h: str) -> bool:
        r, g, b = _hex_to_rgb(h)
        mx, mn = max(r, g, b), min(r, g, b)
        sat = (mx - mn) / max(mx, 1)
        return sat < 0.12

    chromatics = [h for h in ordered_hex if not _is_neutral(h)]
    neutrals = [h for h in ordered_hex if _is_neutral(h)]

    primary = chromatics[0] if chromatics else ordered_hex[0]
    secondary = chromatics[1] if len(chromatics) > 1 else (neutrals[0] if neutrals else primary)
    accent = chromatics[2] if len(chromatics) > 2 else (neutrals[-1] if neutrals else primary)

    return Palette(
        primary=primary,
        secondary=secondary,
        accent=accent,
        neutrals=neutrals,
        full=ordered_hex,
    )


def _resolve_fonts(samples: list[dict]) -> Fonts:
    if not samples:
        default = FontRole(family="Calibri", weight=400, size_pt=18)
        return Fonts(title=default, body=default)

    # Group by role: by size_pt — largest = title, middle = body, smallest = caption
    sorted_samples = sorted(samples, key=lambda s: s["size_pt"], reverse=True)

    def _modal_role(group: list[dict]) -> FontRole:
        # most common (family, weight) in group, average size
        fam_weight_counter: Counter = Counter()
        for s in group:
            fam_weight_counter[(s["family"], s["weight"])] += s["area"] or 1
        (family, weight), _ = fam_weight_counter.most_common(1)[0]
        sizes = [s["size_pt"] for s in group if s["family"] == family and s["weight"] == weight]
        avg_size = float(np.median(sizes)) if sizes else float(group[0]["size_pt"])
        # most common color
        color_counter: Counter = Counter()
        for s in group:
            if s["color"]:
                color_counter[s["color"]] += 1
        color = color_counter.most_common(1)[0][0] if color_counter else None
        return FontRole(family=family, weight=weight, size_pt=round(avg_size, 1), color=color)

    n = len(sorted_samples)
    title_group = sorted_samples[: max(1, n // 5)]  # top 20% by size
    body_group = sorted_samples[max(1, n // 5) : max(2, 4 * n // 5)]
    caption_group = sorted_samples[max(2, 4 * n // 5) :] if n >= 5 else []

    title = _modal_role(title_group)
    body = _modal_role(body_group) if body_group else title
    caption = _modal_role(caption_group) if caption_group else None
    return Fonts(title=title, body=body, caption=caption)


def _layout_frequencies(layout_seqs: list[list[LayoutId]]) -> tuple[list[LayoutFrequency], list[LayoutId]]:
    flat: list[LayoutId] = [l for seq in layout_seqs for l in seq]
    if not flat:
        return [], []
    counts = Counter(flat)
    total = sum(counts.values())
    freqs = [
        LayoutFrequency(id=lid, frequency=round(c / total, 3))
        for lid, c in counts.most_common()
    ]
    # canonical rhythm: most common per "stage" (start, middle, end) across decks
    rhythm: list[LayoutId] = []
    for seq in layout_seqs:
        if seq:
            rhythm.append(seq[0])
            break
    # middle: most common non-first/last across decks
    mid_counter: Counter = Counter(l for seq in layout_seqs for l in seq[1:-1])
    if mid_counter:
        rhythm.extend([lid for lid, _ in mid_counter.most_common(3)])
    # closing
    last_counter: Counter = Counter(seq[-1] for seq in layout_seqs if seq)
    if last_counter:
        rhythm.append(last_counter.most_common(1)[0][0])
    return freqs, rhythm


def _resolve_logos(image_data: list[dict]) -> list[LogoFingerprint]:
    """Anything that appears in ≥ half the decks is a logo candidate."""
    if not image_data:
        return []
    n_decks = len(image_data)
    aggregate: dict[str, dict] = {}
    for deck in image_data:
        for h, info in deck.items():
            slot = aggregate.setdefault(h, {"decks": 0, "count": 0, "anchors": [], "sizes": []})
            slot["decks"] += 1
            slot["count"] += info["count"]
            slot["anchors"].extend(info["anchors"])
            slot["sizes"].extend(info["sizes"])

    out: list[LogoFingerprint] = []
    for h, info in aggregate.items():
        if info["decks"] < max(1, n_decks // 2):
            continue
        anchor = Counter(info["anchors"]).most_common(1)[0][0] if info["anchors"] else None
        avg_sz = float(np.mean(info["sizes"])) if info["sizes"] else None
        out.append(
            LogoFingerprint(
                image_hash=h,
                occurrences=info["count"],
                anchor=anchor,
                avg_size_pct=round(avg_sz, 2) if avg_sz else None,
            )
        )
    return sorted(out, key=lambda l: -l.occurrences)


def build_profile(name: str, deck_paths: Iterable[Path]) -> StyleProfile:
    """Run extract_deck_features over every deck and aggregate into a StyleProfile."""
    deck_paths = list(deck_paths)
    if not deck_paths:
        raise ValueError("No decks supplied")

    all_colors: Counter = Counter()
    all_fonts: list[dict] = []
    all_layouts: list[list[LayoutId]] = []
    all_images: list[dict] = []
    summaries: list[DeckSummary] = []

    for path in deck_paths:
        feats = extract_deck_features(path)
        all_colors.update(feats["colors"])
        all_fonts.extend(feats["font_samples"])
        all_layouts.append(feats["layout_seq"])
        all_images.append(feats["images"])
        summaries.append(
            DeckSummary(
                path=feats["path"],
                slide_count=feats["slide_count"],
                layouts=feats["layout_seq"],
            )
        )

    palette = _cluster_palette(all_colors)
    fonts = _resolve_fonts(all_fonts)
    layouts, rhythm = _layout_frequencies(all_layouts)
    logos = _resolve_logos(all_images)

    return StyleProfile(
        name=name,
        source_decks=summaries,
        palette=palette,
        fonts=fonts,
        layouts=layouts,
        rhythm=rhythm,
        logos=logos,
    )
