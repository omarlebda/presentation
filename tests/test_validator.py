"""Validator unit tests — proves auto-repair behavior."""

from __future__ import annotations

from src.hooks.validator import StyleGuideRules, validate_plan
from src.schema import (
    Fonts,
    FontRole,
    LayoutFrequency,
    Palette,
    StyleProfile,
)


def _profile_with(layouts: list[str]) -> StyleProfile:
    return StyleProfile(
        name="t",
        palette=Palette(primary="#000000", secondary="#FFFFFF", accent="#FF0000"),
        fonts=Fonts(
            title=FontRole(family="Inter", size_pt=32, weight=700),
            body=FontRole(family="Inter", size_pt=18, weight=400),
        ),
        layouts=[LayoutFrequency(id=l, frequency=0.1) for l in layouts],  # type: ignore[arg-type]
        rhythm=[],
    )


def _rules(**overrides) -> StyleGuideRules:
    r = StyleGuideRules()
    for k, v in overrides.items():
        setattr(r, k, v)
    return r


def test_layout_not_in_profile_is_remapped():
    profile = _profile_with(["bullets", "section"])  # no stat_callout
    plan = {
        "title": "T",
        "slides": [
            {"layout": "title", "title": "T"},
            {"layout": "stat_callout", "title": "Big number", "stat_value": "10x"},
            {"layout": "closing_cta", "title": "Next steps"},
        ],
    }
    res = validate_plan(plan, profile, _rules())
    assert res.ok
    assert res.repaired_plan["slides"][1]["layout"] == "bullets"
    codes = [v.code for v in res.violations]
    assert "layout_not_in_profile" in codes


def test_bullets_truncated_to_cap():
    profile = _profile_with(["bullets"])
    plan = {
        "title": "T",
        "slides": [
            {"layout": "title", "title": "T"},
            {"layout": "bullets", "title": "Many", "bullets": [f"b{i}" for i in range(8)]},
            {"layout": "closing_cta", "title": "End"},
        ],
    }
    res = validate_plan(plan, profile, _rules(max_bullets_per_slide=3))
    assert len(res.repaired_plan["slides"][1]["bullets"]) == 3
    assert any(v.code == "too_many_bullets" for v in res.violations)


def test_missing_image_nulled():
    profile = _profile_with(["image_left", "title", "closing_cta"])
    plan = {
        "title": "T",
        "slides": [
            {"layout": "title", "title": "T"},
            {"layout": "image_left", "title": "X", "image_path": "no/such/file.png"},
            {"layout": "closing_cta", "title": "End"},
        ],
    }
    res = validate_plan(plan, profile, _rules())
    assert res.repaired_plan["slides"][1]["image_path"] is None
    assert any(v.code == "missing_image" for v in res.violations)


def test_missing_title_prepended():
    profile = _profile_with(["bullets"])
    plan = {
        "title": "T",
        "slides": [
            {"layout": "bullets", "title": "Hi", "bullets": ["x"]},
            {"layout": "closing_cta", "title": "End"},
        ],
    }
    res = validate_plan(plan, profile, _rules())
    assert res.repaired_plan["slides"][0]["layout"] == "title"
    assert any(v.code == "missing_title_slide" for v in res.violations)


def test_missing_closing_appended():
    profile = _profile_with(["bullets"])
    plan = {
        "title": "T",
        "slides": [
            {"layout": "title", "title": "T"},
            {"layout": "bullets", "title": "Hi", "bullets": ["x"]},
        ],
    }
    res = validate_plan(plan, profile, _rules())
    assert res.repaired_plan["slides"][-1]["layout"] == "closing_cta"
    assert any(v.code == "missing_closing_slide" for v in res.violations)


def test_thank_you_only_closer_replaced():
    profile = _profile_with(["bullets"])
    plan = {
        "title": "T",
        "slides": [
            {"layout": "title", "title": "T"},
            {"layout": "closing_cta", "title": "Thank you"},
        ],
    }
    res = validate_plan(plan, profile, _rules())
    last = res.repaired_plan["slides"][-1]
    assert last["title"] != "Thank you"
    assert any(v.code == "thank_you_only_closing" for v in res.violations)


def test_rules_extracted_from_markdown():
    md = "## Structure\n- No more than 4 bullets per slide.\n"
    rules = StyleGuideRules.from_markdown(md)
    assert rules.max_bullets_per_slide == 4


def test_clean_plan_no_violations():
    profile = _profile_with(["bullets", "title", "closing_cta"])
    plan = {
        "title": "T",
        "slides": [
            {"layout": "title", "title": "T"},
            {"layout": "bullets", "title": "Hi", "bullets": ["one", "two"]},
            {"layout": "closing_cta", "title": "Next steps", "body": "Reply by Friday."},
        ],
    }
    res = validate_plan(plan, profile, _rules())
    assert res.ok
    assert len(res.violations) == 0
