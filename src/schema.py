from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


LayoutId = Literal[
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


class FontRole(BaseModel):
    family: str
    weight: int = 400
    size_pt: float
    color: str | None = None


class Fonts(BaseModel):
    title: FontRole
    body: FontRole
    caption: FontRole | None = None


class Palette(BaseModel):
    primary: str
    secondary: str
    accent: str
    neutrals: list[str] = Field(default_factory=list)
    full: list[str] = Field(default_factory=list, description="All extracted colors, frequency-ordered")


class LayoutFrequency(BaseModel):
    id: LayoutId
    frequency: float
    sample_slide_indices: list[int] = Field(default_factory=list)


class LogoFingerprint(BaseModel):
    image_hash: str
    occurrences: int
    anchor: Literal["top-left", "top-right", "bottom-left", "bottom-right", "center"] | None = None
    avg_size_pct: float | None = None


class DeckSummary(BaseModel):
    path: str
    slide_count: int
    layouts: list[LayoutId]


class StyleProfile(BaseModel):
    name: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    source_decks: list[DeckSummary] = Field(default_factory=list)
    palette: Palette
    fonts: Fonts
    layouts: list[LayoutFrequency] = Field(default_factory=list)
    rhythm: list[LayoutId] = Field(default_factory=list, description="Most common slide-type ordering")
    logos: list[LogoFingerprint] = Field(default_factory=list)
    notes: str | None = None


# ---------- Generation plan ----------


class SlidePlan(BaseModel):
    layout: LayoutId
    title: str | None = None
    subtitle: str | None = None
    bullets: list[str] = Field(default_factory=list)
    body: str | None = Field(default=None, description="Free-text paragraph (used by quote/section)")
    stat_value: str | None = Field(default=None, description="Big number / headline figure for stat_callout")
    stat_label: str | None = None
    image_path: str | None = Field(default=None, description="Path to an image in assets/ or knowledge-base/")
    notes: str | None = Field(default=None, description="Speaker notes")


class DeckPlan(BaseModel):
    title: str
    audience: str | None = None
    slides: list[SlidePlan]


class GenerationResult(BaseModel):
    deck_path: str
    plan_path: str
    thumbnails: list[str] = Field(default_factory=list)
    profile: str
    slide_count: int


# ---------- Validation / hook output ----------


ViolationSeverity = Literal["info", "warning", "error"]


class Violation(BaseModel):
    code: str
    severity: ViolationSeverity
    slide_index: int | None = None
    message: str
    field: str | None = None
    before: object | None = None
    after: object | None = None
    repaired: bool = False


class ValidationResult(BaseModel):
    ok: bool
    repaired_plan: dict
    violations: list[Violation] = Field(default_factory=list)


HookMode = Literal["strict", "advisory"]


class HookEvent(BaseModel):
    phase: Literal["pre", "post"]
    tool: str
    mode: HookMode
    decision: Literal["allow", "repair", "deny"]
    violations: list[Violation] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class RunLog(BaseModel):
    stem: str
    profile: str
    mode: HookMode = "advisory"
    started_at: datetime = Field(default_factory=datetime.utcnow)
    finished_at: datetime | None = None
    retries: int = 0
    final_status: Literal["ok", "repaired", "failed"] = "ok"
    events: list[HookEvent] = Field(default_factory=list)
    deck_path: str | None = None
    error: str | None = None
    qa: "QAReport | None" = None


# ---------- QA / vision review ----------


class SlideScore(BaseModel):
    index: int
    score: int = Field(ge=0, le=100)
    issues: list[str] = Field(default_factory=list)
    suggestion: str | None = None


class QAReport(BaseModel):
    aggregate_score: int = Field(ge=0, le=100)
    threshold: int = 80
    summary: str | None = None
    slides: list[SlideScore] = Field(default_factory=list)
    cycles: int = 1
    failing_slide_indices: list[int] = Field(default_factory=list)


# Resolve forward ref
RunLog.model_rebuild()
