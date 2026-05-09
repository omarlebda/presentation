# Implementation Plan — Agency Deck Generator

**Companion to:** [`prd.md`](./prd.md)
**Tracker:** [`progress.md`](./progress.md)
**Date:** 2026-05-09
**Plan version:** v2 — agency / multi-client pivot

> v1 of the plan covered a single-user "make my deck" tool through P9. P0–P4 of that plan are shipped, including the **Skill-driven generator** (`src/subagents/skill_generator.py`) which produced 88/100 QA decks in live testing. v2 keeps that engine and rebuilds everything around it: auth, clients, projects, typed references, chat-based editing loop, save-back, and the always-on style quality prompt.

---

## What's already done (do not redo)

| Capability | Where |
|---|---|
| ✅ FastAPI + Next.js 14 scaffold, dev environment, Docker plan | `src/api/`, `web/` |
| ✅ Vendored & Windows-patched Anthropic PPTX Skill | `src/skills/pptx/` |
| ✅ `markitdown[pptx]` + PyMuPDF + `pptxgenjs` Node runtime | `runtime/`, `pyproject.toml` |
| ✅ Skill-driven agent (Claude Agent SDK + Bash/Read/Write/Edit) | `src/subagents/skill_generator.py` |
| ✅ Vision QA reviewer (Anthropic SDK direct, structured tool-use) | `src/subagents/qa_reviewer.py` |
| ✅ Run log persistence (`outputs/<stem>.run.json`) | `src/hooks/runs.py` |
| ✅ Style guide loader + GET/PUT API + UI | `src/tools/style_guide.py`, `web/app/style-guide/` |
| ✅ Single-user generate UI with SSE log + thumbnails + per-slide QA badges | `web/app/generate/`, `web/components/SlideQAPanel.tsx` |
| ✅ Live e2e validated: 5-slide LLM deck, 3.5 min, QA 88/100 | `outputs/skill1.pptx` |

> What we **retire** in v2: the hardcoded `render_pptx.py` renderer + the deterministic `DeckPlan` schema + the PreToolUse plan validator. Those were single-user MVP scaffolding. The Skill-driven agent replaces them.

---

## Tech stack (additions on top of what's already in repo)

| Layer | Add |
|---|---|
| DB | PostgreSQL 16 + SQLAlchemy 2 + Alembic migrations |
| Auth | `passlib`/`argon2`, `python-jose` for JWT, `resend` (or SES) for magic-link email |
| Storage | `boto3` + MinIO container in dev / S3 in prod, behind a small `BlobStore` interface |
| Queue (light) | Redis + `arq` for the per-agency generation semaphore (P12) |
| Observability | OpenTelemetry exporter + Sentry |

---

## Phase 5 — Auth + DB schema + storage layer (week 1 of v2)

**Goal:** turn the single-user app into one with real users, real data, and a place to put files. No new product features yet.

**Backend**
- Provision Postgres (Docker Compose service) + Alembic.
- Models: `User`, `Client`, `Project`, `Reference`, `Generation`, `GenerationMessage` (per PRD §7.3).
- `BlobStore` interface with `LocalDriver` (dev) and `S3Driver` (prod) — same API: `put(key, file)`, `get(key)`, `signed_url(key)`, `delete(key)`.
- Auth: magic-link email + JWT issuance; `current_user` FastAPI dependency.
- `/auth/request-link`, `/auth/callback?token=...`, `/auth/me`, `/auth/logout`.
- Migrate existing `outputs/`, `profiles/`, `knowledge-base/` to be agency-scoped folders inside the new blob store interface (the existing files keep working via the local driver).

**Frontend**
- `/login` page (email field → "we sent you a link").
- `/auth/callback` route.
- Auth context + protected layout — every page except `/login` requires a session.
- Sign-out menu.

**Tests / CI**
- `tests/test_auth.py` — magic-link round trip; expired token rejection; `current_user` enforcement on a protected route.

**Exit criteria**
- Two distinct employees can sign in and see the same shared data.
- All existing endpoints require auth (or are explicitly public).
- `BlobStore` swappable via env var.

---

## Phase 6 — Clients & Projects (weeks 2–3)

**Goal:** the entity hierarchy. Employees can create, browse, and manage clients and the projects under them.

**Backend**
- `/clients` (GET, POST), `/clients/:cid` (GET, PUT, DELETE-soft).
- `/clients/:cid/projects` (GET, POST), `/clients/:cid/projects/:pid` (GET, PUT, DELETE-soft).
- Logo upload sub-route per entity, persisted via `BlobStore`, served via signed URL.
- Search/filter on clients (`?q=` substring + `?archived=`).
- Audit log writes on every create/update/delete.

**Frontend**
- `/clients` — list (cards with logo + name + project count + last activity), search, "New client" CTA.
- `/clients/[cid]` — header (logo, name, description editable inline), project grid, "New project" CTA, "Archive client" action.
- `/clients/[cid]/projects/[pid]` — project workspace shell with tabs: **References** | **Generate** | **Decks** | **Settings**. (Tab content lands in P7+.)
- Breadcrumbs + persistent left nav.
- Empty states for every list view.

**Tests**
- Playwright smoke: sign-in → create client → create project → archive → confirm archived clients hidden by default.

**Exit criteria**
- One employee can model an agency's roster: 5+ clients, 2+ projects each, with logos and descriptions, in under 10 min.
- Soft-archive prevents deletes when generations exist.

---

## Phase 7 — Typed Reference manager (weeks 3–4)

**Goal:** reference uploads with real types, previews, and the "primary design" mechanic.

**Backend**
- `/projects/:pid/references` — `GET` (list, filter by `kind`), `POST` (multipart upload, requires `kind`).
- `/references/:rid` — `GET` (metadata), `PUT` (rename, retag, edit notes), `DELETE`.
- `/projects/:pid/references/:rid/preview` — returns thumbnail (pptx → grid jpg via existing skill `thumbnail.py`; pdf → first-page png via PyMuPDF; image → resized).
- `/projects/:pid/primary-design` — `GET`, `PUT` (sets `Project.primary_design_ref_id`, must reference a `design_pptx`).
- Quotas: per-file size by kind (PRD §FR-12); per-project total; clear 413 errors with remaining-quota in response body.
- Bulk endpoints: `POST /projects/:pid/references/bulk-delete`, `POST .../bulk-retag`.

**Frontend**
- **References tab** of project workspace:
  - Upload zone with kind selector (radio chips: `context_pptx` / `design_pptx` / `pdf` / `image` / `report`)
  - Filter chips (same kinds + "all")
  - Reference card: thumbnail, filename, kind tag, size, uploaded-by + when, notes editor, kebab menu (rename, retag, delete)
  - "Set as primary design" star button on `design_pptx` cards
  - Bulk-select mode with toolbar
- File preview drawer for any reference (lightbox style).

**Tests**
- pytest: upload of each kind, retag rejection (cannot retag a pptx as image), primary-design enforcement.
- Playwright: upload 1 of each kind, set primary, bulk-delete two references.

**Exit criteria**
- Project workspace looks like a real reference library, not a flat list.
- Primary design pptx is enforced as a precondition for generation in P8.

---

## Phase 8 — Multi-source context pipeline + scope selection (weeks 5–6)

**Goal:** rebuild the Generate tab around the new entity model, wire all the typed references into the context the agent receives, and add scope selection.

**Backend**
- `src/ingestion/` modules:
  - `pptx_text.py` — wraps `markitdown` for `context_pptx` references.
  - `pptx_design.py` — wraps the existing skill `thumbnail.py` + a slimmed-down palette/font extractor (re-use logic from the retired `extract_style.py` but only for *advisory* metadata, NOT to constrain the agent).
  - `pdf.py` — PyMuPDF text + page count + first-page thumbnail.
  - `image.py` — Pillow re-encode + sanity check.
  - `report.py` — markitdown over .docx/.xlsx/.pdf reports + table extraction.
- `src/agents/context_builder.py`:
  - Inputs: `Generation` object, `scope`
  - Loads project (or all of client's projects if `client_all`)
  - Pulls every reference, runs the right ingestion module per `kind`
  - Honors token budget: design ref + user prompt are always-in; content refs ranked by `(kind priority, recency, size penalty)` until budget hit
  - Returns: `{ design_thumbnails: [paths], content_text: str, asset_paths: [paths], cited_refs: [ref_ids] }`
- `POST /generations` — accepts: `client_id`, `project_id?`, `scope`, `topic`, `audience`, `slide_count`, `outline?`, `overrides`. Creates a `Generation` row, runs `skill_generator` with the assembled context, streams SSE events.
- `skill_generator.py` is updated to accept the assembled context bundle (replacing the old `knowledge-base/` glob).
- The **always-on quality prompt** (PRD §5.10) is loaded from `src/subagents/prompts/quality.md` and prepended to every system prompt. Versioned — generations record which version they used.

**Frontend**
- **Generate tab** of project workspace:
  - Scope picker (`This project` / `All projects of <client>`)
  - Brief / audience / slide count / outline form
  - "Style overrides" collapsible: palette hex inputs, font override, image drop zone, tone slider
  - Primary-design selector (defaulted to the project's primary if set; otherwise dropdown of available `design_pptx`)
  - "Generate" CTA blocked with clear CTA if no design ref exists
  - Progress panel consuming the SSE stream (events: `analyzing_reference`, `assembling_context`, `authoring`, `qa_thumbnails`, `qa_score`, `done`)

**Tests**
- pytest: ingestion of each ref type produces non-empty content; context_builder respects budget; missing primary-design returns a 412 with helpful body.
- Live test: generate a deck for one of the user's real clients with mixed reference kinds; verify QA aggregate ≥ 80.

**Exit criteria**
- Generation works for both scopes.
- Output decks visibly reflect the design pptx's palette and fonts.
- Citations appear in speaker notes when content refs were used.

---

## Phase 9 — Chat editing loop + version timeline + revert (weeks 7–8)

**Goal:** turn Generate into a chat surface. Every chat turn revises slides; every state is restorable.

**Backend**
- `GenerationMessage` table populated on every chat turn (user + assistant + occasional system).
- `POST /generations/:gid/messages` — appends a user message, kicks off the editor sub-agent, streams the response over SSE. Body includes optional dropped image attachments.
- `src/subagents/editor.py` — Claude Agent SDK with Bash + Read + Write + Edit. System prompt includes: the always-on quality prompt, the prior `runtime/build.js`, and the user's instruction. Outputs an updated `build.js`, re-renders just the affected slide(s) (or the full deck), and produces fresh thumbnails.
- Slide-scoped revisions: editor edits only the affected slide function in `build.js`, runs node, captures only the changed thumbnails. Full-deck revisions: re-render everything.
- Snapshots: every assistant turn that produces a new `.pptx` writes the file to a versioned key (`generations/<gid>/v<n>.pptx`) and stores `deck_snapshot_storage_key` on the message. Soft cap of 20 turns per generation.
- `POST /generations/:gid/messages/:mid/revert` — sets the active deck back to that snapshot.

**Frontend**
- Generate tab pivots after the first deck lands:
  - **Left column:** chat thread with the agent. User messages, agent responses, dropped images inline.
  - **Right column:** persistent thumbnail grid + per-slide QA badges; clicking a thumbnail prefills the chat with "Revise slide N: ".
- Version timeline along the bottom: each turn = a dot; click to revert; current state highlighted.
- "Add image to this turn" drop zone in the chat composer.
- Soft-cap warning at 15 turns ("consider accepting + iterating in a fresh generation").

**Tests**
- pytest: editor produces valid `.pptx` on a slide-scoped edit; revert restores prior snapshot byte-identically; image attachment flows into agent context.
- Playwright: full conversation — generate, "redo slide 3 with a stat callout", "swap palette to navy + orange", revert to v2, accept.

**Exit criteria**
- Slide-level revisions complete in < 90 s.
- Revert is instant and lossless.
- The chat thread is the canonical record of how a deck was produced.

---

## Phase 10 — Style overrides UI + ad-hoc image library + always-on quality prompt (week 9)

**Goal:** let users push the agent in directions the references don't capture, without breaking quality bar.

**Backend**
- `Generation.overrides_json` schema: `{ palette: string[]?, fonts: { display, body }?, tone?, ad_hoc_images: string[] }`.
- Ad-hoc image upload endpoint: `POST /generations/:gid/assets` — files persisted under `generations/<gid>/assets/`, paths surfaced to the agent.
- Quality prompt loader reads from `src/subagents/prompts/quality.md`, version-tagged on disk; admin-only PUT endpoint for editing.
- The agent **always** receives the quality prompt; user overrides cannot disable it.

**Frontend**
- Generate form's "Style overrides" panel becomes substantial:
  - Palette: chip row with paste-hex input, "sample from a reference" picker, "reset"
  - Fonts: display/body family pickers (Google Fonts + system fonts)
  - Tone: small slider/radio (more conservative ↔ more energetic)
  - Image drop zone for "use these in this run"
  - "Save these as project references" checkbox post-generation
- Admin (when role exists) gets an Edit button on the agency style guide page that also exposes the always-on quality prompt with a "preview affected generations" warning.

**Tests**
- pytest: overrides land in the agent's context; ad-hoc images make it onto slides; quality prompt is in every generation's recorded `quality_prompt_version`.

**Exit criteria**
- Overriding the palette to "navy + orange" produces a navy + orange deck without breaking layout/spacing rules.
- Ad-hoc images appear on slides where they make sense.

---

## Phase 11 — Save-back loop + accepted-deck-as-reference (week 10)

**Goal:** every accepted deck flows back into the system as future fuel.

**Backend**
- "Accept & download" endpoint: `POST /generations/:gid/accept` →
  - Marks generation `accepted`
  - Saves the final `.pptx` + thumbnails to permanent storage
  - Creates a new `Reference` of `kind=context_pptx` on the originating project (auto-named, with `notes: "auto-saved from generation <gid>: <topic>"`, `origin: generated`)
  - Returns the signed download URL
- Decks list endpoint enriched with origin tag.
- "Promote to design reference" action — `POST /generations/:gid/promote-design` — re-tags the saved-back reference as `design_pptx`.
- Context-builder de-prioritizes `origin: generated` references when picking design analogs (PRD risk #4).

**Frontend**
- Final-deck card shows: download button, "Save another copy as design reference" toggle, "Open in PowerPoint" link (where supported).
- **Decks** tab of project workspace: chronological list of past generations with previews, accept status, prompt summary, "duplicate as starting point" action.
- Reference cards visually distinguish `origin: generated` vs uploaded.

**Tests**
- pytest: accept flow creates exactly one new reference; promote-design changes its kind; the next generation that runs over that project picks it up.
- Playwright: generate → accept → confirm the deck appears in references → start a new generation → see the saved-back deck listed in available context.

**Exit criteria**
- Accepted decks become available as references within the same session.
- Origin tagging correctly biases the context builder.

---

## Phase 12 — Polish, observability, deploy, RBAC v0 (weeks 11–12)

**Goal:** production-ready.

**Backend**
- OpenTelemetry traces across: ingestion modules, context builder, generator, editor, QA reviewer.
- `structlog` JSON logs with `agency_id` / `user_id` / `generation_id` propagated.
- Sentry (errors only).
- Concurrency limit: Redis semaphore caps concurrent generations per agency at 4; queued jobs surface position via SSE.
- Cost meter: every Anthropic API call records token counts → surface USD estimate per generation.
- Per-employee monthly budget (admin-overrideable).
- RBAC v0: `role` field on `User` (`employee` | `admin`); admin-only endpoints (style-guide PUT, quality-prompt PUT, audit-log GET).

**Frontend**
- Empty states + loading skeletons across every page.
- Keyboard shortcuts (`g c` clients, `g p` projects, `g r` references, `g g` generate, `cmd/ctrl+s` saves).
- Cost banner on the generate page.
- Admin pages: users list, audit log, edit always-on quality prompt.

**Ops**
- `docker-compose.prod.yml` (api, web, postgres, minio, redis, libreoffice, caddy/TLS).
- Backup script for postgres + blob store.
- README runbooks: generation failing, blob store full, API key rotation.
- GitHub Actions CI: lint (ruff, eslint), type-check (mypy, tsc), test (pytest, playwright), build images.

**Tests**
- Lighthouse budget on the generate page (TTFB, INP).
- Load test: 10 concurrent users, 50 generations queued; ensure semaphore + UI feedback work.

**Exit criteria**
- Fresh VM → `docker compose up` → working app in < 15 min.
- One incident-style runbook for "generations are failing" exists and works.
- Owner signs off after running a real client deck end-to-end.

---

## Cross-cutting concerns (applies to every phase)

- **Privacy:** raw client material never leaves the user's environment except for the Anthropic API call; quality prompt is the only thing the agent sees that didn't come from the user's library.
- **Determinism:** same `(prompt, primary design ref, style guide, quality prompt version)` produces visually-equivalent decks; pin the model version in `Generation.model` for reproducibility.
- **Cost discipline:** Haiku for ingestion summarization + QA scoring; Opus for authoring + editor sub-agent. Cache nothing per-generation; cache the rendered design-ref thumbnails per-reference (regenerate only on re-upload).
- **Accessibility:** all UI keyboard-navigable, WCAG AA contrast even in dark mode.
- **Failure mode:** every long operation streams progress; nothing is a black box for more than 5 seconds.

---

## Milestones

| Milestone | End of | What "done" looks like |
|---|---|---|
| **M0** | (already shipped) | Skill-driven generator producing 88/100 QA decks for one user |
| **M1** | P5 | Multi-user sign-in works; data is real |
| **M2** | P7 | Reference manager is usable end-to-end |
| **M3** | P8 | Generation respects scope and uses real references; primary design enforced |
| **M4** | P9 | Chat editing feels like working with a designer |
| **M5** | P11 | Accepted decks save back; the loop closes |
| **M6** | P12 | Production-deployed; admin role + cost meter + observability live |

---

## Open trade-offs the next session must decide

1. **Scope of M-V-P** — is the gate at M3 (generation works) or M4 (chat editing works)? M3 is shippable; M4 is the differentiator.
2. **Postgres vs SQLite** — agency installs may be small; SQLite + Litestream is meaningfully simpler. Postgres is the default unless an agency-side reason emerges.
3. **Ad-hoc image library** retention — purge after generation accept, or persist as project assets by default?
4. **Quality-prompt edit surface** — UI in v2, or admin-edits-the-file-and-redeploys until v2.1?
5. **Per-client style guide** — defer to v2.1, or fold into P10?
