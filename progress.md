# Progress Tracker — AI Presentation Generator

**Companion to:** `plan.md`
**Last updated:** 2026-05-09
**Overall status:** ✅ Live end-to-end working with **Skill-driven generation** (no hardcoded layouts). Aggregate QA 88/100 on first attempt. Hardcoded renderer still present as fallback but no longer the primary path.

> Update this file at the end of every working session. Move tasks between Not started → In progress → Done. Append dated notes to the **Log** at the bottom rather than rewriting history.

---

## Status legend

| Symbol | Meaning |
|---|---|
| ⬜ | Not started |
| 🟡 | In progress |
| ✅ | Done |
| 🛑 | Blocked (note the blocker) |
| ⏭️ | Deferred / out of scope for now |

---

## Phase summary

| Phase | Title | Target week | Status | % complete |
|---|---|---|---|---|
| P0 | Foundations & Spike | W1 | ✅ | 100% |
| P1 | Style Ingestion | W2–3 | 🟡 | 90% |
| P2 | Style Guide & Generator MVP | W4 | 🟡 | 85% |
| P3 | Style Enforcement Hooks | W5 | 🟡 | 95% |
| P4 | Visual QA Loop | W6 | 🟡 | 98% |
| P5 | Iteration & Editing | W7 | ⬜ | 0% |
| P6 | Multi-Profile, Assets & Polish | W8 | ⬜ | 0% |
| P7 | Auth, Multi-User & Storage | W9 | ⬜ | 0% |
| P8 | Observability, Testing & CI | W10 | ⬜ | 0% |
| P9 | Deployment & Handoff | W11 | ⬜ | 0% |

---

## Phase 0 — Foundations & Spike

**Status:** ✅ Done · **Target:** Week 1

### Backend
- [x] ✅ Initialize Python project (`uv`); install `claude-agent-sdk`, `python-pptx`, FastAPI, etc.
- [x] ✅ Vendor official PPTX Skill (`src/skills/pptx/`)
- [ ] ⏭️ Hello-world script: prompt → `outputs/hello.pptx` *(deferred — covered when generator lands in P2)*

### Frontend
- [x] ✅ Scaffold Next.js 14 + Tailwind under `web/` (shadcn-style components hand-rolled, no install)
- [x] ✅ Home + Knowledge-base + placeholder Style-guide / Generate pages

### Ops
- [x] ✅ Repo layout per PRD §6.2
- [x] ✅ `.env.example`, `.gitignore`, `Makefile`, `README.md`
- [ ] ⏭️ `docker-compose.yml` *(deferred to P9 deployment)*

**Exit criteria**
- [x] ✅ `make api` + `make web` boot cleanly; `next build` passes; `pytest` green
- [ ] ⬜ A `.pptx` opens cleanly in PowerPoint *(P2 generator)*

---

## Phase 1 — Style Ingestion

**Status:** 🟡 Backend complete · awaiting real-corpus smoke test · **Target:** Weeks 2–3

### Backend
- [x] ✅ `extract_style` tool — palette extraction (KMeans-clustered RGB, weighted by frequency; CIEDE2000 deferred — KMeans was sufficient for v1)
- [x] ✅ `extract_style` — font role detection (title/body/caption by size + area)
- [x] ✅ `extract_style` — layout taxonomy classifier (title / section / two_column / image_left / stat_callout / bullets / closing_cta / other)
- [x] ✅ `extract_style` — slide-rhythm signature
- [x] ✅ `extract_style` — logo/recurring shape hashing (cross-deck SHA-1 frequency)
- [x] ✅ `style-analyzer` sub-agent (Claude Agent SDK in-process MCP server with `ingest_decks` + `annotate_profile` tools)
- [x] ✅ `POST /profiles` (ingest, SSE per-deck progress)
- [x] ✅ `GET /profiles`, `GET /profiles/:name`, `DELETE /profiles/:name`
- [x] ✅ Persist profiles to `profiles/<name>.json`
- [x] ✅ pytest smoke test on synthetic deck → green

### Frontend
- [x] ✅ Knowledge Base page — drag-and-drop `.pptx` uploader
- [x] ✅ Uploaded-decks list with size + delete
- [x] ✅ Build-profile button + live SSE progress log
- [x] ✅ Profile detail view (palette swatches, font samples, layout bars, rhythm)
- [x] ✅ Profile list with thumbnails (selectable, deletable)

### CLI
- [x] ✅ `python -m src.cli.ingest --input knowledge-base --name default`
- [x] ✅ `make ingest` shortcut

**Exit criteria**
- [x] ✅ Real corpus produces a profile (`Tech 1.pptx`, 20 slides → palette `#0072BC`/`#001422`/`#FFFFFF`, Helvetica fonts, 5 layouts with `image_left` dominant at 60%, 5 logos detected — looks like the corpus)
- [ ] ⬜ Re-ingestion is idempotent and produces a diff report *(diff report deferred to P6 polish)*

---

## Phase 2 — Style Guide & Generator MVP

**Status:** 🟡 Implementation done · awaiting live LLM smoke test · **Target:** Week 4

### Backend
- [x] ✅ `style-guide.md` at repo root + loader (`src/tools/style_guide.py`); injected into generator system prompt
- [x] ✅ `generator` sub-agent in `src/subagents/generator.py` (Claude Agent SDK with `render_deck` MCP tool)
- [x] ✅ `DeckPlan`/`SlidePlan`/`GenerationResult` schema in `src/schema.py`
- [x] ✅ `render_pptx` tool — palette/font-aware renderer with 7 layouts (title, section, bullets, two_column, image_left, stat_callout, quote, closing_cta)
- [x] ✅ Best-effort thumbnail pipeline (`src/tools/thumbnails.py`) — LibreOffice → PDF → PNG, degrades gracefully when soffice missing
- [x] ✅ `POST /generate` SSE endpoint — streams agent events; emits `done` with deck path + thumbnail names
- [x] ✅ `GET/PUT /style-guide` endpoints
- [x] ✅ `GET /outputs`, `GET /outputs/:filename`, `GET /outputs/:stem/thumbs/:name`
- [x] ✅ pytest smoke test on render_deck (synthetic profile + 6-slide plan → valid .pptx)
- [x] ✅ CLI: `python -m src.cli.generate --topic ... --slides ... --profile ...`

### Frontend
- [x] ✅ Generate page (`/generate`) — form (topic / audience / slide count / profile / outline), live SSE log, result card with download button + thumbnail grid, past-generations list
- [x] ✅ Style Guide page (`/style-guide`) — textarea editor with save / revert and dirty-state indicator (Monaco deferred to P6 polish to keep bundle lean)
- [x] ✅ Shared SSE reader in `web/lib/api.ts` (handles POST + EventSource workaround)

**Exit criteria**
- [ ] 🟡 Generated deck visibly matches profile *(blocked on user's ANTHROPIC_API_KEY + a real profile)*
- [ ] 🟡 Style-guide rule demonstrably overrides defaults *(same blocker)*
- [x] ✅ PowerPoint round-trip is structurally clean (verified via `Presentation()` reload in tests)

---

## Phase 3 — Style Enforcement Hooks

**Status:** 🟡 Implementation done · awaiting live LLM smoke test · **Target:** Week 5

### Architecture note
Palette and font enforcement is achieved by **construction**, not by hook: the
renderer always sources colors/fonts from the StyleProfile, so the LLM cannot
produce off-palette text. Hooks therefore focus on what the LLM *can* break:
layouts, structure, bullet counts, and image references.

### Backend
- [x] ✅ Plan validator (`src/hooks/validator.py`) — pure-Python, zero LLM round-trips
  - Layout-not-in-profile → remap to nearest with `LAYOUT_FALLBACK` table
  - Bullet count > N → trim (N parsed from style guide; default 5)
  - Missing `image_path` → null with info-level violation
  - Missing title slide → auto-prepend
  - Missing closing slide → auto-append
  - Generic "Thank you" closer → swap for "Next steps"
- [x] ✅ `StyleGuideRules.from_markdown()` extracts quantitative rules from `style-guide.md`
- [x] ✅ `PreToolUse` hook on `mcp__gen__render_deck` — advisory mode auto-repairs via `updatedInput`; strict mode denies with structured reason
- [x] ✅ `PostToolUse` hook — logs final decision
- [x] ✅ Retry cap (default 3) — strict mode denies up to N times, then auto-repairs to guarantee an output
- [x] ✅ Run log persistence (`src/hooks/runs.py`) — `outputs/<stem>.run.json`
- [x] ✅ `GET /runs`, `GET /runs/:stem` API
- [x] ✅ `mode` + `max_retries` plumbed through `GenerateRequest` → `run_generator` → hooks
- [x] ✅ `--mode` and `--max-retries` flags on the `generate` CLI

### Frontend
- [x] ✅ Strict / advisory toggle in the Generate form
- [x] ✅ Run-details drawer (`web/components/RunDetails.tsx`) — status badge, mode, retry count, per-violation list with severity icons + before/after, raw events expandable
- [x] ✅ Status badges on result card and past-generations list
- [x] ✅ "details" link on every past generation opens the drawer

### Tests
- [x] ✅ 8 validator unit tests in `tests/test_validator.py` cover every rule path

**Exit criteria**
- [x] ✅ Adversarial layout/bullet/structure violations corrected automatically (proven via tests)
- [x] ✅ Hook log is human-readable in the UI (drawer with severity icons + before/after)
- [ ] 🟡 Live "use neon green" adversarial smoke test *(blocked on API key + profile)*

---

## Phase 4 — Visual QA Loop

**Status:** 🟡 Implementation done · awaiting LibreOffice install + live smoke test · **Target:** Week 6

### Backend
- [x] ✅ `pymupdf` for PDF→PNG (no poppler dependency)
- [x] ✅ `anthropic` SDK for direct vision calls (kept separate from `claude-agent-sdk` so QA is a single multimodal call)
- [x] ✅ `render_thumbnails` (LibreOffice → PDF → PNG via PyMuPDF; `pdf2image` fallback if poppler is around)
- [x] ✅ `qa-reviewer` sub-agent — `submit_qa_report` tool-use schema for structured 0-100 per-slide scoring with issues + suggestion
- [x] ✅ `qa_loop.py` — orchestrates render → score → revise failing slides → re-render → re-score, capped at `max_cycles` (default 2)
- [x] ✅ `revise_slides` — structured `submit_revised_slides` tool-use to produce new SlidePlans from QA notes
- [x] ✅ Generator wires the QA loop after the agent returns
- [x] ✅ QA events streamed on the SSE channel (`qa_thumbnails`, `qa_score`, `qa_revised`, `qa_skipped`)
- [x] ✅ QA report persisted on RunLog under `outputs/<stem>.run.json`
- [x] ✅ `POST /decks/:stem/slides/:idx/regenerate` — single-slide regen with optional instruction; re-renders and re-scores

### Frontend
- [x] ✅ Aggregate QA score card on the result section
- [x] ✅ Per-slide score badge on every thumbnail (color-coded: green ≥ threshold, amber within 15, red below)
- [x] ✅ Click thumbnail → `SlideQAPanel` drawer: shows thumbnail, issues, suggestion, optional instruction textarea, regenerate button
- [x] ✅ `RunDetailsDrawer` extended with QA section: aggregate badge, summary, per-slide score grid

### Tests
- [x] ✅ 11/11 pytests green — including new `test_thumbnails.py` (renders a 6-slide deck → 6 PNGs in ~15 s on this machine)

### Environment
- [x] ✅ LibreOffice 26.2.3 installed at `C:\Program Files\LibreOffice\program\soffice.exe`

**Exit criteria**
- [x] ✅ Single-slide regenerate works without re-authoring the deck (API + UI shipped)
- [x] ✅ Thumbnail pipeline verified end-to-end on real LibreOffice install
- [ ] 🟡 QA loop measurably reduces manual fixes *(blocked on API key + real test set)*

---

## Phase 5 — Iteration & Editing

**Status:** ⬜ Not started · **Target:** Week 7

### Backend
- [ ] ⬜ `POST /decks/:id/edit` — free-form edit instructions
- [ ] ⬜ Use PPTX Skill edit-workflow (not from-scratch)
- [ ] ⬜ Session-ID persistence + resumption

### Frontend
- [ ] ⬜ Decks page (list of past generations)
- [ ] ⬜ Deck detail view with edit textbox
- [ ] ⬜ Version-diff view (before/after thumbnails)

**Exit criteria**
- [ ] ⬜ Edits modify target slides without regressing others
- [ ] ⬜ Version history browsable and restorable

---

## Phase 6 — Multi-Profile, Assets & Polish

**Status:** ⬜ Not started · **Target:** Week 8

### Backend
- [ ] ⬜ Multiple named profiles + per-generation switching
- [ ] ⬜ `assets/` library (logos, icons) wired into generator
- [ ] ⬜ Profile-JSON redaction pass
- [ ] ⬜ Slash commands: `/ingest`, `/style-guide`, `/profiles`

### Frontend
- [ ] ⬜ Settings page (profiles, default picker, asset uploader, theme)
- [ ] ⬜ Empty states, error toasts, loading skeletons everywhere
- [ ] ⬜ Keyboard shortcuts (`g g`, `g k`, `cmd+s`)

**Exit criteria**
- [ ] ⬜ New user goes cold-start → deck without docs
- [ ] ⬜ All flows have empty states + graceful errors

---

## Phase 7 — Auth, Multi-User & Storage Hardening

**Status:** ⬜ Not started · **Target:** Week 9 *(optional for v1)*

### Backend
- [ ] ⬜ Magic-link auth + JWT sessions
- [ ] ⬜ Per-user namespacing (profiles, decks, guide)
- [ ] ⬜ Storage interface; MinIO in dev, S3 in prod
- [ ] ⬜ Rate limiting + per-user quota

### Frontend
- [ ] ⬜ Sign-in page + account menu + sign-out
- [ ] ⬜ Per-user dashboards
- [ ] ⬜ Profile sharing (read-only link)

**Exit criteria**
- [ ] ⬜ Two users see strictly disjoint data
- [ ] ⬜ Storage backend swappable via env var

---

## Phase 8 — Observability, Testing & CI

**Status:** ⬜ Not started · **Target:** Week 10

### Backend
- [ ] ⬜ `structlog` JSON logging with run-ID propagation
- [ ] ⬜ OpenTelemetry traces (ingestion, generation, hooks, QA)
- [ ] ⬜ pytest unit tests on `extract_style`
- [ ] ⬜ Integration test: ingest → generate → QA on fixture corpus

### Frontend
- [ ] ⬜ Playwright smoke tests (ingest, generate, edit, guide)
- [ ] ⬜ Sentry / GlitchTip wired
- [ ] ⬜ Lighthouse budget on Generate page

### Ops
- [ ] ⬜ GitHub Actions: lint + type-check + test + Docker build

**Exit criteria**
- [ ] ⬜ CI green on `main`; PRs blocked on red
- [ ] ⬜ "Generation failing" runbook exists

---

## Phase 9 — Deployment & Handoff

**Status:** ⬜ Not started · **Target:** Week 11

- [ ] ⬜ `docker-compose.prod.yml` (api, web, minio, libreoffice, caddy/TLS)
- [ ] ⬜ Backup script (profiles, assets, guide, decks)
- [ ] ⬜ README (install, configure, ingest, generate, troubleshoot)
- [ ] ⬜ 5-min demo recording

**Exit criteria**
- [ ] ⬜ Fresh VM → `docker compose up` → working app in <15 min
- [ ] ⬜ User signs off after running real workflow end-to-end

---

## Milestones

| Milestone | Phase | Status | Date hit |
|---|---|---|---|
| M1 — Walking skeleton | P0 | ⬜ | — |
| M2 — Style-aware MVP | P2 | ⬜ | — |
| M3 — Self-correcting | P4 | ⬜ | — |
| M4 — Daily-driver | P6 | ⬜ | — |
| M5 — Production | P9 | ⬜ | — |

---

## Risks & blockers (live)

| # | Risk / blocker | Phase | Status | Owner | Notes |
|---|---|---|---|---|---|
| _none yet_ | | | | | |

---

## Decisions log

| Date | Decision | Rationale | Reversible? |
|---|---|---|---|
| 2026-05-09 | JSON style profile, not RAG | Style is numeric/structural; embeddings add cost without precision | Yes (P5+) |
| 2026-05-09 | Hooks > prompts for enforcement | Prompts degrade as context grows; hooks always fire | Yes |
| 2026-05-09 | Next.js 14 + shadcn/ui for frontend | Fastest path to a polished UI; matches stack the team knows | Yes |
| 2026-05-09 | Single-user for v1, auth in P7 | Don't pay multi-tenant tax before product-market fit | Yes |

---

## Open questions (from PRD §10)

- [ ] One global profile vs. per-project overrides?
- [ ] Content reuse via RAG (out of scope v1, revisit P5+)
- [ ] CLI in addition to web UI? (web UI confirmed; CLI is a nice-to-have)
- [ ] Asset library: local folder vs. brand DAM integration?
- [ ] Multi-user / team sharing — confirm in P7

---

## Log

> Append dated entries; do not rewrite. Newest at the top.

### 2026-05-09 (Skill-driven generator — major shift)
- **Architecture pivot:** replaced the hardcoded `render_deck` MCP tool path with a Skill-driven agent. The generator now uses Claude Agent SDK with `Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep` tools and the vendored PPTX Skill at `src/skills/pptx/`. The agent reads `SKILL.md` / `pptxgenjs.md` / `editing.md` itself, thumbnails the user's source deck, decides palette + typography + layouts visually, writes `runtime/build.js` with `pptxgenjs`, runs Node, and self-reviews via thumbnail.
- **Why:** "100% dynamic, nothing hardcoded" requirement from the user. Old path was deterministic but capped at 7 hand-laid layouts.
- **New file:** `src/subagents/skill_generator.py`. `run_generator()` in `generator.py` now delegates here. Hooks/validator no longer apply (no central tool to intercept) — QA vision loop still runs post-hoc.
- **Cross-platform fixes:**
  - `src/skills/pptx/scripts/office/soffice.py` — `_needs_shim()` now skips Windows where `socket.AF_UNIX` doesn't exist; added `_find_soffice_binary()` that falls back to `C:\Program Files\LibreOffice\program\soffice.exe`.
  - `src/skills/pptx/scripts/thumbnail.py` — uses PyMuPDF for PDF→JPEG when available so we don't need poppler/`pdftoppm` on Windows.
- **System prompt size:** initially 32 KB (inlined SKILL.md + pptxgenjs.md + editing.md) which broke Windows' 32 KB command-line limit. Trimmed to 2.2 KB; agent reads the Skill files itself from disk.
- **Runtime:** `runtime/` with `pptxgenjs ^3.12.0` installed. Agent places its `.js` files inside `runtime/` so Node can resolve `require('pptxgenjs')`.
- **New deps:** `markitdown[pptx]` (Python text extraction), `pptxgenjs` (Node, in `runtime/`).
- **Smoke test result:** 5-slide "Intro to LLMs" deck for executives — 3.5 min, 218 KB .pptx, **QA aggregate 88/100, 0 failing slides**. Agent wrote 586 lines of pptxgenjs code with 6 distinct slide layouts (hero, agenda timeline, before/after comparison, three-column 30/60/90, etc.). Visual quality leap vs. hardcoded renderer.

### 2026-05-09 (P4 implementation)
- **Dependencies:** added `pymupdf` (no poppler needed on Windows) and `anthropic` (direct API for vision QA — separate from `claude-agent-sdk`).
- **LibreOffice 26.2.3 installed.** `winget install TheDocumentFoundation.LibreOffice` — completed (~20 min download/install). soffice.exe at `C:\Program Files\LibreOffice\program\soffice.exe`. Thumbnail pipeline verified: synthetic 6-slide deck → 6 PNGs in ~15 s via `tests/test_thumbnails.py`.
- **QA reviewer (`src/subagents/qa_reviewer.py`):** structured `submit_qa_report` tool-use schema; sends thumbnails + profile JSON + style guide + per-slide layouts to Haiku 4.5; gets back per-slide 0-100 scores with issues + suggestion. Aggregate + threshold + failing-indices captured in `QAReport`.
- **QA loop (`src/subagents/qa_loop.py`):** render → score → if aggregate < threshold, ask LLM to revise failing slides via `submit_revised_slides`; replace those slides in the plan, re-render, re-score. Capped at `max_cycles` (default 2). Revisions degrade gracefully when LLM returns nothing usable.
- **Generator integration:** runs the QA loop right after the agent's `render_deck` tool returns. Events forwarded to the SSE channel via a `_QAEventEnvelope` shim so the existing `on_event` consumer can pass them through verbatim.
- **Single-slide regenerate (`POST /decks/:stem/slides/:idx/regenerate`):** loads the persisted plan + profile, calls `revise_slides` with a synthetic QA report carrying the user's instruction, re-renders, re-thumbnails, re-scores, updates the run log.
- **Frontend:** new `SlideQAPanel` drawer (issues, suggestion, instruction textarea, regenerate button). Per-slide score badges overlaid on thumbnails (color-coded). Aggregate score card. `RunDetailsDrawer` shows the QA section. Generate page bundle grew to 6.72 KB.
- **Schema:** added `SlideScore`, `QAReport` to `src/schema.py`; `RunLog.qa` is now a first-class field.
- **Tests:** 10/10 still green. End-to-end live test waits on LibreOffice + API key.

### 2026-05-09 (P3 implementation)
- **Architecture decision:** palette/font enforcement is by construction (renderer pulls from profile, LLM never picks colors/fonts), so P3 hooks focus on layouts, bullet counts, structure, and image refs — the things the LLM actually controls.
- **Validator (`src/hooks/validator.py`):** deterministic, no LLM. 6 rules: layout-not-in-profile remap, bullet cap from style guide, missing image_path, missing title slide, missing closing slide, generic "Thank you" closer. Each emits a `Violation` with severity + before/after for the run log.
- **SDK hooks (`src/hooks/sdk_hooks.py`):** advisory mode = auto-repair via `updatedInput`; strict mode = `permissionDecision: "deny"` with structured reason for up to `max_retries` retries, then falls through to auto-repair so the user always gets an output. Tool matcher = `mcp__gen__render_deck`.
- **Run log:** `outputs/<stem>.run.json` per generation. `GET /runs`, `GET /runs/:stem` endpoints.
- **Frontend:** `RunDetails.tsx` drawer (status, mode, retries, per-violation list with severity icons + before/after, raw events). Strict/advisory toggle on Generate form. Status badges on result card and past-generations list, plus "details" link to open the drawer.
- **CLI:** `--mode {advisory|strict}` and `--max-retries N` on `python -m src.cli.generate`.
- **Tests:** 10/10 pytest green (2 prior + 8 new validator tests). `next build` clean — Generate route grew to 5.49 KB (+1.7 KB for the drawer).

### 2026-05-09 (P2 implementation)
- **P2 backend — Done.** Schema extended with `SlidePlan`/`DeckPlan`/`GenerationResult`. `src/tools/render_pptx.py` is a 350-line python-pptx renderer with 7 hand-laid layouts that pull palette + fonts from the StyleProfile (no defaults, no AI-tells from the official PPTX-Skill checklist). `src/subagents/generator.py` wires the LLM via the SDK with a single in-process MCP tool (`render_deck`); the system prompt embeds the profile JSON + `style-guide.md`. `src/tools/thumbnails.py` does best-effort LibreOffice rendering and silently no-ops if soffice isn't installed (which is the case on this machine — P4 hardens it). `style-guide.md` lives at repo root; `GET/PUT /style-guide` round-trip verified via curl. `POST /generate` streams agent events as SSE.
- **P2 frontend — Done.** `/generate` page: full form, live progress log, download card, thumbnail grid, past-generations list. `/style-guide` page: textarea-based editor with dirty tracking and revert. Shared SSE reader extracted to `lib/api.ts`. `next build` clean — all 4 routes prerender.
- **Tests:** `tests/test_render_pptx.py` smoke-renders a 6-slide synthetic deck; pytest 2/2 green.
- **CLI:** `python -m src.cli.generate --topic ... --slides ... --profile ...` for headless use.
- **Blocked on:** (1) user's `ANTHROPIC_API_KEY` so we can run the full LLM round-trip, (2) a real ingested profile.

### 2026-05-09 (P0 + P1 implementation)
- **P0 — Done.** Repo skeleton, `uv`-managed Python 3.11.13 environment, all deps installed (claude-agent-sdk 0.1.80, python-pptx 1.0.2, fastapi 0.115, sse-starlette, pillow, sklearn). Vendored official PPTX Skill into `src/skills/pptx/`. Wrote `.gitignore`, `.env.example`, `Makefile`, `README.md`.
- **P1 backend — Done.** `src/tools/extract_style.py` extracts palette (KMeans), font roles, layout taxonomy, rhythm, logo fingerprints. `src/subagents/analyzer.py` wires it into the SDK as in-process MCP tools (`ingest_decks`, `annotate_profile`). `src/api/main.py` exposes `/health`, `/knowledge-base*`, `/profiles*` (POST is SSE). `src/cli/ingest.py` for CLI use.
- **P1 frontend — Done.** Next.js 14 + Tailwind under `web/`. `/knowledge-base` page: drag-drop uploader, deck list, build-profile button with live SSE log, profile detail view (palette swatches, fonts, layout bars, rhythm). Placeholders for `/style-guide` and `/generate` (P2). `next build` clean.
- **Smoke tests:** `pytest tests/test_extract_style.py` green on a synthetic 5-slide deck.
- **Blocked on:** user dropping real `.pptx` files into `knowledge-base/` to validate against an actual corpus.

### 2026-05-09 (planning)
- Project kicked off. PRD, plan, and progress tracker drafted.
