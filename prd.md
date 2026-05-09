# PRD — Agency Deck Generator

**Author:** Solution Architecture
**Owner:** omar@spidersilk.com
**Date:** 2026-05-09
**Status:** Draft v2 — agency / multi-client pivot
**Companion docs:** [`plan.md`](./plan.md), [`progress.md`](./progress.md)

> **What changed from v1:** v1 was a single-user "make my deck" tool. v2 is an **agency app** — multiple clients, each with multiple projects, each with a typed reference library; employees authenticate, pick scope, and iterate on the deck conversationally before downloading. The Skill-driven generator built in v1 (live and producing 88/100 QA decks) is the engine; everything else around it is new.

---

## 1. Problem & Goal

A consulting / services company produces presentations for many clients. Today every deck is rebuilt by hand from scattered material — past decks for tone, brand decks for design, PDFs and reports for context, and the employee's own thinking. The reusable signal lives in those past artifacts but it isn't organized, retrievable, or wired into a generation tool. Off-the-shelf "AI slides" products produce generic output that ignores the brand and the prior work.

**Goal:** ship a web app where employees pick a client, optionally narrow to one of that client's projects, point at the reference library, type a brief, and get back a polished `.pptx` that matches the client's brand and pulls real context from the project's existing material. The interaction continues as a chat-based **editing loop** — slide-level revisions, palette/font overrides, image swaps — until the user accepts the result. Accepted decks become references for future work.

**Non-goals (v2):**
- Real-time collaborative editing (one user per generation session)
- Animation / transition authoring
- Image generation (we use uploaded assets + the design references' visual language)
- Replacing PowerPoint as the editing surface (output is `.pptx` the user opens locally)
- Public sharing / external review portal

---

## 2. Users & Roles

| Role | Capabilities |
|---|---|
| **Employee** | Sign in, browse clients, create/edit clients & projects, upload references, generate decks (project-scoped or client-wide), iterate via chat, download, save-back accepted decks |
| **Admin** *(post-MVP)* | Manage employees, audit generations, set per-client retention, manage the agency-wide style-quality prompt |

v1 of v2 ships with employee-only auth; admin role lands later.

---

## 3. Information Architecture

```
Agency
└── Client (name, description, optional logo)
    └── Project (name, description, optional logo)
        └── References (typed)
            ├── context_pptx     — past decks for content/voice
            ├── design_pptx      — brand/visual reference (palette, fonts, layouts)
            ├── pdf              — reports, briefs, regulatory docs
            ├── image            — photography, diagrams, brand assets
            └── report           — analyses, charts, evaluations
```

A **generation** is scoped to either:
- **A specific project** of a client (uses that project's references + the client's logo), or
- **A whole client** ("client-wide" mode — uses references from *all* of that client's projects when assembling context)

---

## 4. Core User Flow (happy path)

```
Sign in
  → Clients list  ──(new)──► create Client
                    ──(open)──► Projects list  ──(new)──► create Project
                                  ──(open)──► Project workspace
                                                 ├── References tab (CRUD typed uploads)
                                                 └── Generate tab
                                                      ├── pick scope: this project | all of <client>'s projects
                                                      ├── prompt + optional overrides (palette, images, font)
                                                      ├── Generate → live SSE log → preview
                                                      ├── Chat editing loop (revise slides / colors / text)
                                                      └── Accept → download .pptx + save-back as reference
```

---

## 5. Functional Requirements

### 5.1 Authentication & user model
- **FR-1.** Employees sign in via email + password or magic-link.
- **FR-2.** Sessions are JWT-based with refresh; idle timeout 24 h.
- **FR-3.** Every entity (client, project, reference, generation, deck) is owned by the agency and visible to all employees of that agency. Per-user RBAC is post-MVP.
- **FR-4.** Audit trail: every create/update/delete records `actor_id` and `timestamp`.

### 5.2 Clients
- **FR-5.** CRUD with: `name` (required), `description` (markdown), `logo` (optional image, ≤ 2 MB), `created_at`, `archived` flag.
- **FR-6.** A client cannot be hard-deleted while it has active generations; soft-archive instead.
- **FR-7.** Client list view supports search by name and filter by `archived`.

### 5.3 Projects
- **FR-8.** A project belongs to exactly one client. CRUD with: `name`, `description`, optional `logo`.
- **FR-9.** Project view shows: references tab, past generations tab, settings tab.
- **FR-10.** Moving a project to a different client is post-MVP.

### 5.4 References
- **FR-11.** Typed uploads with these `kind` values: `context_pptx`, `design_pptx`, `pdf`, `image`, `report`. UI surfaces the type at upload.
- **FR-12.** Constraints per file: pptx ≤ 50 MB, pdf ≤ 50 MB, image ≤ 10 MB. Total per project: ≤ 1 GB (configurable).
- **FR-13.** References can be: viewed (preview where possible: pptx → thumbnail grid, pdf → first-page render, image → thumbnail), renamed, retyped (e.g. mistakenly uploaded a brand deck as `context_pptx`), and deleted.
- **FR-14.** Each reference stores `original_filename`, `kind`, `size_bytes`, `uploaded_by`, `uploaded_at`, `notes` (free-text the user adds).
- **FR-15.** A `design_pptx` reference can be marked as **primary design** for the project — that one is loaded into every generation as the layout reference unless the user overrides at generation time.
- **FR-16.** Reference manager has bulk operations: bulk delete, bulk re-tag.

### 5.5 Generation: scope & inputs
- **FR-17.** Generate page exposes:
  - **Scope:** `this project` | `client-wide (all of <client>'s projects)`
  - **Topic / brief** (required, multi-line)
  - **Audience** (optional)
  - **Slide count** target (default 12, range 3–40)
  - **Outline hint** (optional, free-form)
  - **Style overrides** (collapsible panel):
    - Custom palette (paste hex codes, override the design pptx's palette)
    - Font override
    - Inline image uploads to use in this run only (not saved as references unless user opts in)
    - Tone override (e.g. "more conservative", "more energetic")
- **FR-18.** A "primary design pptx" must exist (either marked at the project level per FR-15 or selected from a dropdown of the project's `design_pptx` references at generation time). If none exists for the chosen scope, the UI blocks with a clear "upload a design reference first" CTA.

### 5.6 Generation: multi-source context assembly
- **FR-19.** The agent receives, in priority order:
  1. **Always-on quality prompt** (§5.10) — non-negotiable design standards
  2. **Agency style guide** (the existing `style-guide.md`, editable in the UI)
  3. **User prompt + overrides** for this run
  4. **Design reference**: the primary `design_pptx` thumbnailed and surfaced to the agent for visual analysis (palette + fonts + layout patterns)
  5. **Client logo**: passed as a usable asset path
  6. **Content references**: every `context_pptx` (text via markitdown), every `pdf` (text via PyMuPDF / markitdown), every `report` (text + tables), every `image` (made available as a usable asset path)
- **FR-20.** The agent must cite which reference each material claim came from in its speaker notes (e.g. "from `q1-results.pdf` p. 4").
- **FR-21.** Token budget: context assembly trims oldest / least-relevant material first; never trims the design reference or the quality prompt.

### 5.7 Generation: execution
- **FR-22.** The Skill-driven agent (already shipped — `src/subagents/skill_generator.py`) authors the deck via `pptxgenjs` in `runtime/`.
- **FR-23.** SSE stream emits these events to the UI: `started`, `analyzing_reference`, `assembling_context`, `authoring`, `qa_thumbnails`, `qa_score`, `done`.
- **FR-24.** First generation of a 12-slide deck completes in < 5 min on a warm cache.

### 5.8 Editing loop (chat)
- **FR-25.** Once the deck is rendered, the Generate page becomes a **chat surface** for that generation:
  - Left: chat thread with the agent
  - Right: live preview (thumbnails + per-slide score badges)
- **FR-26.** Supported user instructions in chat:
  - "Redo slide 4 as a stat callout with the 38% number."
  - "Swap the palette to navy + warm orange."
  - "Use this image for slide 3" (drag-drop in chat).
  - "Make the closing slide quieter."
  - "Re-do slides 5 and 6 — they overlap."
- **FR-27.** Each chat turn either (a) re-renders the affected slides only and updates thumbnails, or (b) re-renders the whole deck if the user asks for global changes.
- **FR-28.** Each turn is a checkpoint — the user can revert to any prior state from a version timeline.
- **FR-29.** No chat turn ever loses the deck — the previous accepted state is always recoverable.

### 5.9 Approval & save-back
- **FR-30.** "Accept & download" finalizes the deck and:
  - Persists the final `.pptx` and per-slide thumbnails
  - Marks the generation `accepted`
  - Saves a copy back into the project's references as `context_pptx` with auto-generated `notes` ("generated <date> for prompt: <topic>")
  - The save-back is opt-out, not opt-in
- **FR-31.** Re-using an accepted deck as a `design_pptx` reference is a one-click action from the deck's detail view.

### 5.10 Always-on style quality prompt (the "fixed prompt")

This prompt is **prepended to every generation system prompt** and cannot be overridden by the user's brief. It encodes the agency's non-negotiable design quality bar.

```
You are a senior presentation designer producing client-facing work
for a professional agency. Apply these non-negotiable standards to
every slide you create.

## Layout & spacing
- Maintain a 0.5" (≥ 36pt) safe margin on all four edges of every
  slide. No shape, text, image, or accent may enter the safe margin.
- Place text inside dedicated text boxes with internal padding ≥ 12pt
  left/right and ≥ 8pt top/bottom.
- NEVER overlap text boxes or shapes that contain copy. Use grids,
  columns, or new slides if content does not fit.
- Respect a consistent grid throughout the deck: elements align to
  the same vertical and horizontal axes from slide to slide.
- Vertical rhythm: leave ≥ 12pt of breathing room between adjacent
  elements (title↔body, bullet↔bullet, card↔card).

## Typography
- Hierarchy: title ≥ 28pt bold; body 14–18pt regular; captions 10–12pt
  in a muted tone.
- Use at most 2 type families across the deck (display + body).
- Body text is LEFT-aligned by default. Center only on hero / title /
  closing slides.
- Line length 30–70 characters. If body wraps past 4 lines, split.

## Color
- Use ONLY colors sourced from (or close matches to) the project's
  primary design reference. Never introduce off-palette colors.
- WCAG AA minimum: 4.5:1 contrast for body text against its background.
- Dominance: one color carries 60–70% visual weight; supporting
  tones share the rest; one sharp accent for emphasis.

## Density & visual elements
- Maximum 5 bullets per slide. If more, split.
- Every slide must include at least one non-textual element
  (shape, icon, chart, image, divider, callout).
- No "wall of text" slides. If body cannot breathe, split.

## Structure
- Open with a title slide. Close with a slide that gives a clear
  next step (NEVER a generic "Thank you").
- Insert section dividers between major topic shifts.
- Speaker notes capture context that doesn't fit on the slide.

## Self-review (before stopping)
- Render thumbnails of your output and inspect every slide.
- If you observe ANY of: text overflowing its box, overlapping shapes,
  text inside the 0.5" safe margin, off-palette color, missing visual
  element on a content slide — revise the build script and re-render.
- Stop only when every slide passes the checklist above.
```

This text is the source-of-truth for design quality. Admins can edit it; employees can read it but not bypass it.

### 5.11 Asset library at generation time
- **FR-32.** "Add image to this run" supports drag-drop and pastes the file into a temporary asset folder for the generation. The agent receives the path. After acceptance, the user can opt to save these images as project references.

### 5.12 Style guide (agency-wide)
- **FR-33.** The existing `style-guide.md` (already editable in the UI) is treated as the **agency's** standing rules and is loaded into every generation across every client/project. Per-client guides are post-MVP.

---

## 6. Non-Functional Requirements

| Area | Requirement |
|---|---|
| **Latency** | Cold generation of a 12-slide deck < 5 min. Slide-level revision in chat < 90 s. |
| **Throughput** | Tens of concurrent generations without user-visible degradation; queue overflow at 50. |
| **Multi-tenant isolation** | All queries scoped by `agency_id` (the agency owns the install for v2). When the product later supports cross-agency, every query gains a tenant predicate. |
| **Determinism** | Same `(prompt, design ref, style guide)` produces visually-equivalent decks. Content phrasing may vary. |
| **Privacy** | References never leave the user's environment. The Anthropic API call is the only egress; no third-party storage of source material. |
| **Audit** | Every generation, edit, reference upload/delete is logged with `actor_id`, `entity_id`, `timestamp`, `event`. 90-day retention. |
| **Reliability** | Failed generations leave artifacts intact; the chat surface shows a structured error and a "retry" button. |
| **Cost transparency** | Each generation displays a token + USD estimate after completion. Soft per-employee monthly budget; alert at 80%, block at 100% (admin-overrideable). |

---

## 7. Architecture & Tech Stack

### 7.1 Components

| Layer | Choice |
|---|---|
| **Frontend** | Next.js 14 (App Router) + TypeScript + Tailwind + shadcn-style primitives |
| **Backend** | FastAPI (Python) — same process as the agent runtime |
| **Database** | PostgreSQL (clients, projects, references metadata, generations, chat threads, users) |
| **File storage** | S3-compatible object store (MinIO in dev, S3 in prod) for `.pptx`, PDFs, images, thumbnails |
| **Auth** | Magic-link + JWT (Resend / SES for email); per-user sessions |
| **Generation engine** | Existing Skill-driven agent (Claude Agent SDK + vendored Anthropic PPTX Skill + `pptxgenjs` Node runtime) |
| **Vision QA** | Existing `qa_reviewer.py` (Anthropic SDK direct, multimodal, structured tool-use) |
| **File processing** | `markitdown[pptx]`, `pymupdf`, `python-pptx`, `Pillow` |
| **Observability** | `structlog` JSON logs + OpenTelemetry traces + Sentry (errors) |
| **Deployment** | Docker Compose (dev), single-VM or Fly.io / ECS (prod) behind Caddy/TLS |

### 7.2 Repository layout (target)

```
.
├── prd.md · plan.md · progress.md · style-guide.md · README.md
├── pyproject.toml · uv.lock
├── runtime/                        # Node runtime for pptxgenjs
│   └── package.json + node_modules
├── src/
│   ├── api/
│   │   ├── main.py                 # FastAPI app + route registration
│   │   ├── routers/
│   │   │   ├── auth.py             # /auth/login, /auth/me, magic-link
│   │   │   ├── clients.py          # /clients/*
│   │   │   ├── projects.py         # /clients/:cid/projects/*
│   │   │   ├── references.py       # /projects/:pid/references/*
│   │   │   ├── generations.py      # /generations/* (SSE + chat)
│   │   │   └── style_guide.py      # GET/PUT /style-guide
│   │   └── deps.py                 # auth deps, DB session, current_user
│   ├── db/
│   │   ├── models.py               # SQLAlchemy models
│   │   ├── migrations/             # Alembic
│   │   └── session.py
│   ├── storage/
│   │   ├── blob.py                 # S3-compatible interface
│   │   └── local.py                # filesystem driver (dev)
│   ├── ingestion/                  # context extractors
│   │   ├── pptx_text.py            # markitdown wrapper
│   │   ├── pptx_design.py          # palette/font/thumbnail extraction
│   │   ├── pdf.py                  # pymupdf wrapper
│   │   └── image.py
│   ├── subagents/
│   │   ├── skill_generator.py      # ✅ shipped — Skill-driven authoring
│   │   ├── qa_reviewer.py          # ✅ shipped — vision QA
│   │   ├── editor.py               # NEW — handles chat edits, slide-level revisions
│   │   └── prompts/
│   │       ├── quality.md          # the always-on §5.10 prompt
│   │       └── editor.md           # editor sub-agent system prompt
│   ├── skills/pptx/                # ✅ vendored official Skill (Windows-patched)
│   ├── tools/
│   │   ├── style_guide.py          # ✅ shipped
│   │   └── thumbnails.py           # ✅ shipped
│   └── hooks/
│       ├── runs.py                 # ✅ shipped — run logs
│       └── validator.py            # ✅ shipped — post-hoc deck validation
├── web/
│   ├── app/
│   │   ├── (auth)/                 # login, magic-link callback
│   │   ├── clients/                # list + detail
│   │   ├── clients/[cid]/projects/[pid]/
│   │   │   ├── references/
│   │   │   ├── generate/           # generate + chat editing
│   │   │   ├── decks/              # past generations
│   │   │   └── settings/
│   │   └── style-guide/
│   ├── components/
│   └── lib/api.ts
└── tests/
```

### 7.3 Data model (illustrative)

```python
class User(Base):
    id: UUID; email: str; name: str; password_hash: str | None
    role: Literal["employee", "admin"]
    created_at: datetime

class Client(Base):
    id: UUID; name: str; description: str | None
    logo_url: str | None; archived: bool
    created_by_id: UUID; created_at: datetime

class Project(Base):
    id: UUID; client_id: UUID; name: str; description: str | None
    logo_url: str | None
    primary_design_ref_id: UUID | None     # FR-15
    created_at: datetime

class Reference(Base):
    id: UUID; project_id: UUID
    kind: Literal["context_pptx","design_pptx","pdf","image","report"]
    original_filename: str; storage_key: str; size_bytes: int
    notes: str | None
    uploaded_by_id: UUID; uploaded_at: datetime

class Generation(Base):
    id: UUID; created_by_id: UUID
    scope: Literal["project","client_all"]
    client_id: UUID; project_id: UUID | None
    prompt: str; audience: str | None; slide_count: int
    overrides_json: dict                    # palette, fonts, ad-hoc images
    status: Literal["running","accepted","abandoned","failed"]
    deck_storage_key: str | None
    created_at: datetime; accepted_at: datetime | None

class GenerationMessage(Base):            # the chat thread
    id: UUID; generation_id: UUID
    role: Literal["user","assistant","system"]
    content: str
    deck_snapshot_storage_key: str | None  # for revert points
    created_at: datetime
```

---

## 8. Phased Delivery (executive summary)

The full plan with tasks, exit criteria and weeks lives in [`plan.md`](./plan.md). Headline phases:

| Phase | Title | Cuts in at |
|---|---|---|
| **P0–P4** | Single-user MVP + Skill-driven generation | ✅ shipped |
| **P5** | Auth + DB schema + storage layer | week 1 of v2 |
| **P6** | Clients & Projects (CRUD + UI) | weeks 2–3 |
| **P7** | Typed Reference manager (uploads, previews, retag, primary design) | weeks 3–4 |
| **P8** | Multi-source context pipeline + scope selection | weeks 5–6 |
| **P9** | Chat editing loop + version timeline + revert | weeks 7–8 |
| **P10** | Style overrides UI + ad-hoc image library + always-on quality prompt | week 9 |
| **P11** | Save-back loop + accepted-deck-as-reference | week 10 |
| **P12** | Polish, observability, deploy, RBAC v0 | weeks 11–12 |

**MVP gate** = P5 + P6 + P7 + P8 (employees can sign in, manage clients/projects, upload references, and generate decks). P9–P12 layer in interactivity, polish, and ops.

---

## 9. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Reference library grows past Anthropic's context window | Smart selection: design ref always; user prompt always; content refs ranked by recency + relevance + size budget; oversized PDFs summarized with markitdown/Haiku before passing to the generator. |
| Multi-source context creates conflicting signals (e.g. two design pptx with different palettes) | A single "primary design" per project (FR-15) is the source of truth. Other design refs are advisory. |
| Chat editing loops could spiral (user keeps revising forever) | Soft cap of 20 turns per generation; warning UI at 15. Accept-and-restart-with-new-brief is encouraged over endless tweaking. |
| Save-back accepted decks as references could pollute future runs with AI artifacts | Tagged distinctly (`origin: generated`); de-prioritized in design analysis (the agent prefers human-uploaded design refs); admin can re-classify. |
| Cost per generation is hard for employees to predict | Token + USD estimate displayed in the chat side-panel after every turn; soft caps per employee per month. |
| Concurrent generations on shared GPU/disk LibreOffice | Generation jobs serialized per agency by a Redis-backed semaphore (max 4 concurrent); UI shows queue position. |
| Sensitive content in references (NDAs, PII) | All processing local + in the user's Anthropic API account. References never indexed by third-party services. Audit log captures every read. |
| The "always-on" quality prompt drifts as agency learns | Versioned. Every generation records which prompt version it used (`quality_prompt_version` field). |

---

## 10. Open Questions

1. **Single-tenant vs multi-tenant from day one?** v2 ships as single-agency. If the product is later sold to other agencies, every entity table needs an `agency_id`; do we add it pre-emptively or migrate later?
2. **Per-client style guides?** Right now there's one agency-wide `style-guide.md`. Some agencies will want client-specific overrides — defer to v2.1?
3. **Asset library scope:** images uploaded mid-chat — saved per-project by default, or per-client?
4. **Editing loop UX:** chat-only, or chat + direct slide-thumbnail-click ("regenerate this one") side by side? (Current preference: both — chat for global, thumbnail click for slide-scoped.)
5. **RBAC:** when does the admin role land? Day 1 a single shared password works; small agencies may push back on full SSO.
6. **Brand check:** should the agent ever refuse a generation (e.g. user override violates a hard agency rule like "never use red")? Or always render and flag?
7. **Versioning of the always-on prompt:** UI to edit it at all in v2, or admin-only config file?

---

## 11. Success Metrics

- **Time to first deck:** new employee → signed in → first accepted deck < 30 min (including reference upload).
- **Round-trip on a real deck:** producing a 15-slide client deck drops from baseline (hours) to < 15 min of attended work.
- **Chat efficiency:** median number of chat turns per accepted deck < 5.
- **Reuse:** ≥ 60% of new generations cite at least one save-back deck as a reference within 3 months.
- **Quality bar:** ≥ 95% of accepted decks pass the always-on style prompt's self-review on first agent attempt (no human fixes).
- **Cost ceiling:** median cost per accepted deck < $3 in API tokens.

---

## 12. References

- Already-shipped engine: [`src/subagents/skill_generator.py`](src/subagents/skill_generator.py)
- Vendored Skill: [`src/skills/pptx/`](src/skills/pptx/)
- Original PRD v1: see git history (commit before this rewrite)
- Anthropic PPTX Skill upstream: https://github.com/anthropics/skills/tree/main/skills/pptx
- Anthropic Agent SDK: https://platform.claude.com/docs/en/agent-sdk/overview
- `pptxgenjs`: https://gitbrent.github.io/PptxGenJS/
