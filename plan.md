# Implementation Plan — AI Presentation Generator

**Companion to:** `prd.md`
**Tracker:** `progress.md`
**Date:** 2026-05-09

This plan turns the PRD into nine executable phases covering backend (Claude Agent SDK), frontend (web UI), and ops. Each phase has scope, deliverables, exit criteria, and owner-agnostic tasks. Update `progress.md` at the end of every working session.

---

## Tech stack at a glance

| Layer | Choice |
|---|---|
| Agent runtime | Claude Agent SDK (Python) |
| Models | `claude-opus-4-7` (generation), `claude-haiku-4-5` (ingestion + QA scoring) |
| PPTX I/O | `python-pptx` (read), official PPTX Skill (write) |
| Visual QA | LibreOffice headless → PDF → `Pillow` thumbnails |
| Backend API | FastAPI (Python) — same process as the agent |
| Frontend | Next.js 14 (App Router) + TypeScript + Tailwind + shadcn/ui |
| Auth (v1) | Single-user local; magic-link + JWT later |
| Storage | Local filesystem + SDK memory store; S3-compatible (MinIO) optional |
| Streaming | Server-Sent Events from FastAPI to the UI |
| Deploy | Docker Compose (dev), single VM or Fly.io (prod) |

---

## Phase 0 — Foundations & Spike (Week 1)

**Goal:** prove the path end-to-end with a throwaway deck; lock the repo skeleton.

**Backend tasks**
- Initialize Python project (`uv` or `poetry`), install `claude-agent-sdk`, `python-pptx`, `pptxgenjs` deps via Node sidecar.
- Wire the official PPTX Skill from `anthropics/skills` (vendor or submodule).
- Write a 30-line script that calls the SDK with one hard-coded prompt and produces `outputs/hello.pptx`.

**Frontend tasks**
- Scaffold Next.js 14 app under `web/` with Tailwind + shadcn/ui.
- One page: a textarea, a "Generate" button, and a results pane that just echoes the request (no backend yet).

**Ops tasks**
- Repo layout per PRD §6.2; add `.env.example`, `.gitignore`, `Makefile`.
- `docker-compose.yml` with two services: `api` and `web` (frontend can hit the API stub).

**Exit criteria**
- `make dev` brings up API + web on localhost.
- A `.pptx` is produced from the CLI script and opens cleanly in PowerPoint.

---

## Phase 1 — Style Ingestion (Weeks 2–3)

**Goal:** turn a folder of `.pptx` files into a versioned `style-profile.json`.

**Backend tasks**
- Implement `extract_style` custom MCP tool (`src/tools/extract_style.py`):
  - Parse slides, masters, theme XML via `python-pptx`.
  - Frequency-weight palette colors; cluster near-duplicates (CIEDE2000, ε ≈ 5).
  - Detect title/body/caption font roles by size + position.
  - Classify each slide into a layout taxonomy (`title`, `section`, `two_column`, `image_left`, `stat_callout`, `closing_cta`, `other`).
  - Compute slide rhythm (Markov-ish ordering signature).
  - Hash recurring shapes/images to identify logos.
- Build `style-analyzer` sub-agent that orchestrates the tool over a folder and writes `profiles/<name>.json`.
- Add `/profiles` API: `POST /profiles` (ingest), `GET /profiles`, `GET /profiles/:name`, `DELETE /profiles/:name`.
- Persist profiles to disk and register them in the SDK memory store.

**Frontend tasks**
- "Knowledge Base" page:
  - Drag-and-drop uploader for `.pptx` (multipart upload, chunked).
  - List of uploaded decks with size, slide count, ingestion status.
  - "Build profile" button → SSE progress stream from the analyzer.
  - Profile detail view: palette swatches, font samples, layout distribution chart, rhythm timeline.
- Profile selector component (used later in the generator).

**Exit criteria**
- Ingesting 5–20 real decks produces a profile a human reviewer agrees "looks like the corpus".
- Re-running ingestion is idempotent and produces a diff report.

---

## Phase 2 — Style Guide & Generator MVP (Week 4)

**Goal:** generate a deck that respects both the profile and a user-editable style guide.

**Backend tasks**
- Implement `style-guide.md` loader; inject into generator system prompt on every run.
- Build `generator` sub-agent: takes `{topic, audience, slide_count, outline?, profile_name}`, calls PPTX Skill, returns deck path + thumbnails.
- Add `/generate` API (SSE): emits events for `outline_drafted`, `slide_authored`, `qa_pass`, `done`.
- Add `/style-guide` API: `GET`, `PUT`.

**Frontend tasks**
- "Generate" page:
  - Form: topic, audience, slide count, profile picker, optional outline textarea.
  - Live progress panel consuming the SSE stream (per-slide ticks).
  - Result view: per-slide thumbnail grid + download button.
- "Style Guide" page: monaco-editor wrapper over `style-guide.md` with save / revert.

**Exit criteria**
- A generated deck visibly matches the profile and obeys at least one rule added to the style guide.
- Round-trip (open in PowerPoint, edit, re-save) does not corrupt the file.

---

## Phase 3 — Style Enforcement Hooks (Week 5)

**Goal:** make style violations impossible, not just unlikely.

**Backend tasks**
- Implement `PreToolUse` hook on PPTX-write operations:
  - Reject off-palette colors (return nearest approved hex).
  - Reject non-whitelisted fonts (return nearest by family/weight).
  - Reject layouts not in the learned set (return closest match).
- Implement `PostToolUse` hook to log every accept/reject with offending value + replacement.
- Cap retries (default 3); on exhaustion, surface a structured error to the UI.

**Frontend tasks**
- "Run details" drawer accessible from any generation: shows hook log (accepted/rejected/replaced), retry count, final QA score.
- Toggle in the Generate form: "strict mode" (hook = reject) vs "advisory mode" (hook = warn).

**Exit criteria**
- Adversarial prompt ("use neon green text") is corrected automatically without user intervention.
- Hook log is visible and human-readable in the UI.

---

## Phase 4 — Visual QA Loop (Week 6)

**Goal:** the agent self-reviews its output before handing it off.

**Backend tasks**
- `render_thumbnails` tool: LibreOffice headless → PDF → `Pillow` PNGs (one per slide).
- `qa-reviewer` sub-agent: feeds thumbnails + profile to Claude vision, scores 0–100 per slide, flags issues (centered body text, repeated layouts, contrast failures, AI tells from the PPTX Skill checklist).
- Retry loop: if average score < threshold (default 80), regenerate failing slides only.
- Stream QA events to the SSE channel.

**Frontend tasks**
- Per-slide score badge on the thumbnail grid.
- Click a slide → side panel with QA notes and a "regenerate this slide" action.
- Aggregate QA score on the deck card.

**Exit criteria**
- QA loop reduces manual fixes by a measurable margin on a held-out test set of 10 prompts.
- Regenerate-single-slide works without re-authoring the whole deck.

---

## Phase 5 — Iteration & Editing (Week 7)

**Goal:** treat each deck as a living artifact, not a one-shot.

**Backend tasks**
- `/decks/:id/edit` API: accepts free-form instructions ("split slide 4", "make slide 7 the new closer", "swap the palette to profile B").
- Use the PPTX Skill's edit workflow (template-edit, not from-scratch).
- Session resumption: every generation persists a session ID; iteration calls reuse it.

**Frontend tasks**
- "Decks" page: list of past generations with thumbnails, profile used, score.
- Deck detail view: per-slide thumbnails + an "instruct" textbox that sends edit commands.
- Diff view between two versions of the same deck (before/after thumbnails side-by-side).

**Exit criteria**
- Edit commands modify the target slide(s) without regressing untouched slides.
- Version history is browsable and restorable.

---

## Phase 6 — Multi-Profile, Assets & Polish (Week 8)

**Goal:** real-world usability for the user's day job.

**Backend tasks**
- Multiple named profiles with switching at generation time.
- `assets/` library: logos, recurring icons; agent picks from this set instead of hallucinating image references.
- Redaction pass on profile JSON (strip incidental text fragments).
- Slash commands surfaced to the SDK: `/ingest`, `/style-guide`, `/profiles`.

**Frontend tasks**
- "Settings" page: list of profiles, default profile picker, asset uploader, theme (light/dark).
- Empty-state polish, error toasts, loading skeletons across all pages.
- Keyboard shortcuts (`g g` → Generate, `g k` → Knowledge Base, `cmd+s` saves the style guide).

**Exit criteria**
- A new user can go cold-start → generated deck without reading documentation.
- All flows have non-empty empty states and graceful error handling.

---

## Phase 7 — Auth, Multi-User & Storage Hardening (Week 9, optional for v1)

**Goal:** stop being a single-user toy.

**Backend tasks**
- Magic-link auth (Resend or SES) + JWT sessions.
- Per-user namespacing on profiles, decks, style guide.
- Swap local filesystem for S3-compatible storage (MinIO in dev, S3 in prod) behind a storage interface.
- Rate limiting + per-user generation quota.

**Frontend tasks**
- Sign-in page, account menu, sign-out.
- Per-user dashboards.
- Sharing: "share profile with teammate" (read-only link).

**Exit criteria**
- Two users on the same instance see strictly disjoint data.
- Storage backend is swappable via env var.

---

## Phase 8 — Observability, Testing & CI (Week 10)

**Goal:** ship with confidence.

**Backend tasks**
- Structured logging (JSON, `structlog`) with run IDs propagated through SSE.
- OpenTelemetry traces for: ingestion, generation, hook decisions, QA scores.
- pytest suite: unit tests on `extract_style`, integration test that runs ingest → generate → QA on a fixture corpus.
- GitHub Actions: lint (ruff, eslint), type-check (mypy, tsc), test, build Docker images.

**Frontend tasks**
- Playwright smoke tests for the four core flows (ingest, generate, edit, style-guide-edit).
- Sentry (or self-hosted GlitchTip) wired up.
- Lighthouse budget on the generate page (TTFB, INP).

**Exit criteria**
- CI green on `main`; PRs blocked on red checks.
- One incident-style runbook exists for "generation is failing".

---

## Phase 9 — Deployment & Handoff (Week 11)

**Goal:** the user can run this on their own infra.

**Tasks**
- Production `docker-compose.prod.yml` (api, web, minio, libreoffice sidecar, caddy reverse-proxy with TLS).
- Backup script for `profiles/`, `assets/`, `style-guide.md`, generated decks.
- README with: install, configure, ingest, generate, troubleshoot.
- Demo recording (5 min) walking the cold-start → generated deck flow.

**Exit criteria**
- Fresh VM → `docker compose up` → working app in under 15 minutes.
- User signs off after running their real workflow end-to-end.

---

## Cross-cutting concerns (apply to every phase)

- **Privacy:** raw deck content never leaves the user's environment; profiles store *style only*, never slide text.
- **Determinism:** same `(profile, guide, prompt)` should produce visually equivalent decks; assert this in CI.
- **Cost discipline:** prefer Haiku for ingestion and QA scoring; reserve Opus for generation. Cache extracted styles aggressively.
- **Accessibility:** all UI components keyboard-navigable, WCAG AA color contrast even in dark mode.
- **Failure mode:** every long-running operation streams progress; nothing is a black box for more than 5 seconds.

---

## Milestones

| Milestone | End of phase | What "done" looks like |
|---|---|---|
| **M1 — Walking skeleton** | P0 | API + web up, one deck generated. |
| **M2 — Style-aware MVP** | P2 | Real corpus → matching deck, guide respected. |
| **M3 — Self-correcting** | P4 | Hooks + QA loop catch and fix violations automatically. |
| **M4 — Daily-driver** | P6 | User uses it for a real client deck without falling back to PowerPoint manually. |
| **M5 — Production** | P9 | Deployed, observable, documented, handed off. |
