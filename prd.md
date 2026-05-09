# PRD — AI Presentation Generator (Claude Agent SDK)

**Author:** Solution Architecture
**Owner:** omar@spidersilk.com
**Date:** 2026-05-09
**Status:** Draft v1

---

## 1. Problem & Goal

Producing on-brand presentations is repetitive: the user already has a body of past decks that encode the "right" layout, color palette, typography, and slide rhythm, but every new deck is rebuilt by hand. Off-the-shelf AI slide generators ignore prior work and produce generic output that does not match the user's house style.

**Goal:** Build a Claude Agent SDK–powered system that (a) ingests the user's existing presentations into a reusable **style knowledge base**, (b) accepts free-form generation instructions plus a persistent **style guide**, and (c) produces a new `.pptx` file that is visually and structurally consistent with the user's prior decks.

**Non-goals (v1):**
- Real-time multi-user collaborative editing
- Animation / transition authoring
- Generating brand-new imagery beyond stock or user-supplied assets
- Replacing PowerPoint as the editing surface (output is `.pptx` the user opens locally)

---

## 2. Target User & Use Cases

**Primary user:** The deck owner (e.g., a consultant, founder, or solutions architect) who repeatedly builds pitch, sales, or status decks in a recognizable house style.

**Core use cases:**
1. **Cold start** — Upload 5–20 past decks; system extracts a style profile.
2. **Generate** — Provide an outline or topic + audience; receive a `.pptx` that matches the learned style.
3. **Style override** — Edit a persistent `style-guide.md` ("titles must be sentence case", "never use red", "every section opens with a divider slide") that the agent obeys on every run.
4. **Iterate** — Regenerate selected slides without rebuilding the whole deck.

---

## 3. Solution Overview

A Claude Agent SDK application built around **Anthropic's official PPTX Skill** ([`anthropics/skills/skills/pptx/SKILL.md`](https://github.com/anthropics/skills/blob/main/skills/pptx/SKILL.md)) extended with custom MCP tools, hooks, and sub-agents.

### High-level flow

```
   ┌────────────────────┐
   │  Upload old PPTX   │──┐
   └────────────────────┘  │
                           ▼
                ┌────────────────────────┐
                │ style-analyzer agent   │  (sub-agent + python-pptx tool)
                │  → style-profile.json  │
                └────────────────────────┘
                           │
   ┌────────────────────┐  │   ┌─────────────────────┐
   │ style-guide.md     │──┼──▶│  generator agent    │
   │ (user instructions)│  │   │  + PPTX Skill       │
   └────────────────────┘  │   │  + custom tools     │
   ┌────────────────────┐  │   └──────────┬──────────┘
   │ Topic / outline    │──┘              │
   └────────────────────┘                 ▼
                                ┌──────────────────────┐
                                │  PreToolUse hook     │
                                │  (style validator)   │
                                └──────────┬───────────┘
                                           ▼
                                ┌──────────────────────┐
                                │ output deck.pptx     │
                                │ + thumbnail QA pass  │
                                └──────────────────────┘
```

---

## 4. Functional Requirements

### 4.1 Knowledge Base — Style Ingestion
- **FR-1.** User can drop one or more `.pptx`/`.ppt` files into a `knowledge-base/` directory (or upload via UI).
- **FR-2.** A `style-analyzer` sub-agent parses each deck via a custom Python tool wrapping `python-pptx` and extracts:
  - Theme colors (RGB) and frequency-weighted palette
  - Font families, sizes, and weights for title vs. body vs. caption
  - Slide-master layout names and their structural patterns (title-only, two-column, image-left, section divider, etc.)
  - Margin/grid metrics from shape positions
  - Logo / recurring-shape fingerprints (image hashes, position)
  - Slide-type ordering patterns (e.g., title → agenda → section → content × N → CTA)
- **FR-3.** Output is a structured `style-profile.json` cached in the SDK **memory store** (`/mnt/memory/style-profile.json`) so it persists across sessions. The user can have multiple named profiles ("client-A", "internal-QBR").
- **FR-4.** A "rebuild profile" command re-runs ingestion when the corpus changes.

> **Why JSON, not RAG:** style is structural and numeric (hex codes, point sizes, grid coordinates). Vector embeddings add cost without precision. Keep it deterministic. (RAG remains an option later for *content* reuse — see §10.)

### 4.2 Style Guide — User Instructions
- **FR-5.** A plain-text `style-guide.md` lives at the project root and is loaded into the generator's system prompt on every run. The agent treats it as a hard constraint.
- **FR-6.** Guide supports free-form rules ("max 5 bullets per slide", "always end with a Q&A slide"). It overrides anything inferred from the corpus when in conflict.
- **FR-7.** A `/style-guide` slash command opens the file for editing.

### 4.3 Generation
- **FR-8.** The generator agent accepts: topic, audience, desired length (slide count), optional outline, and target style profile name.
- **FR-9.** The agent uses the **official PPTX Skill** for actual file authoring (`pptxgenjs` for from-scratch decks, edit-flow for templated decks).
- **FR-10.** The agent must produce an output `.pptx` plus per-slide thumbnail PNGs (via LibreOffice → PDF → image, per the PPTX Skill's QA pattern) for visual review before finalization.
- **FR-11.** A self-review pass uses Claude's vision capability to score the rendered thumbnails against the style profile and flag mismatches; the agent retries up to N times.

### 4.4 Style Enforcement
- **FR-12.** A **`PreToolUse` hook** intercepts every Write/Edit on `.pptx` artifacts (or every call to the PPTX-creation custom tool) and rejects:
  - Colors not in the approved palette (with tolerance ε for near-matches)
  - Fonts outside the whitelist
  - Layouts not present in the learned set
- **FR-13.** Rejections return a structured error to the agent with the offending value and the closest approved alternative, so the model can self-correct.

### 4.5 Iteration
- **FR-14.** User can request "regenerate slide 4" or "redo the section dividers" without rebuilding the deck — agent edits the existing `.pptx` in place via the Skill's edit workflow.
- **FR-15.** Each generation produces a session ID; the user can resume with "tweak the deck from session X".

---

## 5. Non-Functional Requirements

| Area | Requirement |
|---|---|
| **Latency** | First generation of a 15-slide deck < 3 min on a warm cache. |
| **Determinism** | Same inputs + profile + guide → visually equivalent output (same palette, fonts, layout choices). Content phrasing may vary. |
| **Privacy** | All decks processed locally or in user's own cloud; no third-party storage of source material. Style profile stays in user-owned memory store. |
| **Extensibility** | Adding a new slide-type pattern, a new validation rule, or a new output format (Google Slides) should not require touching the generator core. |
| **Observability** | Every generation logs: profile version, guide version, hook rejections, retry count, final QA score. |

---

## 6. Architecture & Tech Stack

### 6.1 Components

| Component | Implementation |
|---|---|
| Runtime | Claude Agent SDK (Python) |
| Model | `claude-opus-4-7` for generation, `claude-haiku-4-5` for ingestion / QA scoring |
| Document I/O | `python-pptx` (read + extract); official **PPTX Skill** (write, leveraging `pptxgenjs` or template editing) |
| Visual QA | LibreOffice headless → PDF → `Pillow` thumbnails → Claude vision review |
| Storage | Local filesystem + SDK memory store (`/mnt/memory/`) for profiles |
| Custom tools | In-process MCP tools: `extract_style`, `validate_palette`, `render_thumbnails`, `score_against_profile` |
| Hooks | `PreToolUse` hook for palette/font/layout validation; `PostToolUse` hook for thumbnail rendering & QA scoring |
| Sub-agents | `style-analyzer`, `generator`, `qa-reviewer` |

### 6.2 Repository Layout (proposed)

```
D:\Bassem Presentation\
├── prd.md                      # this document
├── style-guide.md              # user-editable rules
├── knowledge-base/             # raw uploaded .pptx files
├── profiles/                   # extracted style-profile.json per profile
├── outputs/                    # generated decks + thumbnails
├── src/
│   ├── agent.py                # SDK entry point
│   ├── tools/
│   │   ├── extract_style.py    # python-pptx parser → JSON
│   │   ├── validate.py         # hook implementations
│   │   └── render.py           # LibreOffice thumbnail pipeline
│   ├── subagents/
│   │   ├── analyzer.md
│   │   ├── generator.md
│   │   └── qa_reviewer.md
│   └── skills/
│       └── pptx/               # vendored or referenced from anthropics/skills
└── .claude/
    └── settings.json           # hook + permission config
```

### 6.3 Style Profile Schema (illustrative)

```json
{
  "name": "spidersilk-default",
  "source_decks": 12,
  "palette": {
    "primary":   "#1E2761",
    "secondary": "#7A2048",
    "accent":    "#408EC6",
    "neutral":   ["#F5F5F5", "#222222"]
  },
  "fonts": {
    "title": { "family": "Montserrat", "weight": 700, "size_pt": 36 },
    "body":  { "family": "Open Sans",  "weight": 400, "size_pt": 18 }
  },
  "layouts": [
    { "id": "title",        "frequency": 0.08 },
    { "id": "section",      "frequency": 0.10 },
    { "id": "two_column",   "frequency": 0.35 },
    { "id": "image_left",   "frequency": 0.25 },
    { "id": "stat_callout", "frequency": 0.12 },
    { "id": "closing_cta",  "frequency": 0.10 }
  ],
  "rhythm": ["title", "agenda", "section", "content*", "section", "content*", "closing_cta"],
  "logo": { "path": "assets/logo.png", "anchor": "bottom-right", "size_pct": 4 }
}
```

---

## 7. User Flows

### 7.1 First-time setup
1. User drops past decks into `knowledge-base/`.
2. Runs `claude "ingest knowledge base"` (or a `/ingest` slash command).
3. `style-analyzer` produces `profiles/<name>.json`; agent reports a summary ("Found palette of 4 colors, 6 layouts; dominant rhythm: title → agenda → 3 content blocks → CTA").
4. User reviews and optionally edits `style-guide.md`.

### 7.2 Generate a new deck
1. User: *"Generate a 12-slide investor update for Q2 2026 covering revenue, churn, and roadmap."*
2. Agent loads `style-profile.json` + `style-guide.md`.
3. Drafts an outline, asks for confirmation (one round, optional).
4. Calls PPTX Skill to author slides; hook validates each.
5. Renders thumbnails, runs vision QA, retries up to 2× if score < threshold.
6. Writes `outputs/2026-05-09-investor-update.pptx` and shows thumbnails inline.

### 7.3 Iterate
- *"Slide 4 is too dense — split it into two."* → agent edits in place, reruns QA.

---

## 8. Phased Delivery

| Phase | Scope | Exit criteria |
|---|---|---|
| **P0 — Spike (1 wk)** | Wire SDK + official PPTX Skill; generate any deck end-to-end. | One generic deck produced from a prompt. |
| **P1 — Ingestion (1–2 wk)** | `extract_style` tool + JSON profile schema + analyzer sub-agent. | Running on user's real corpus produces a profile that round-trips visually. |
| **P2 — Style guide & enforcement (1 wk)** | `style-guide.md` loader + `PreToolUse` validation hook. | Guide rules demonstrably override defaults; violations rejected. |
| **P3 — QA loop (1 wk)** | Thumbnail render + vision-based scoring + retry. | Avg QA score ≥ target; retry budget bounded. |
| **P4 — Iteration & polish (1 wk)** | Slide-level edits, multiple named profiles, slash commands. | User can run the full cold-start → generate → iterate flow without manual intervention. |

**MVP = P0 + P1 + P2.** P3 and P4 are quality investments.

---

## 9. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| `python-pptx` cannot extract every visual nuance (gradients, SmartArt, custom XML). | Fall back to raw OOXML inspection for unsupported elements; document known gaps. |
| Generated decks look "AI-ish" (centered text, identical layouts, default blue). | The official PPTX Skill explicitly warns against these — bake its checklist into the QA hook. |
| Hook over-rejects and the agent loops. | Hook returns *closest valid alternative* (nearest palette color, nearest font) so the model converges instead of retrying blindly. Cap retries. |
| Style profile drifts as the user adds new decks. | Versioned profiles; "rebuild" is explicit, not automatic. Diff report on rebuild. |
| LibreOffice unavailable on the user's machine (Windows). | Document install step; provide a Docker-based alternative for the QA pipeline. |
| Sensitive content in old decks leaks into outputs. | Analyzer extracts *style only* — never persists slide text into the profile. Add a redaction pass on profile JSON. |

---

## 10. Open Questions

1. **Profile granularity:** one profile per project, or one global profile with per-project overrides?
2. **Content reuse vs. style-only:** should the KB also surface *reusable text blocks* (boilerplate "About us", standard disclaimers) via RAG? Out of scope for v1, but the hook architecture leaves room.
3. **Delivery surface:** CLI only, or wrap in a small web UI / desktop app? CLI is fastest to MVP.
4. **Asset library:** how are logos, icons, and stock images sourced? Local `assets/` folder vs. integration with a brand DAM.
5. **Multi-user:** does the user expect to share profiles with teammates? Affects storage choice (local memory vs. shared cloud).

---

## 11. Success Metrics

- **Style fidelity:** ≥ 90 % of generated slides pass the palette/font/layout hook on the first try after P3.
- **Time saved:** producing a 15-slide deck drops from baseline (hours) to under 5 minutes of user attention.
- **Iteration cost:** single-slide regeneration < 30 s.
- **User edits:** median number of manual fixes per generated deck trends down release-over-release.

---

## 12. References

- Official PPTX Skill — https://github.com/anthropics/skills/blob/main/skills/pptx/SKILL.md
- Agent Skills overview — https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- Agent SDK overview — https://code.claude.com/docs/en/agent-sdk/overview
- Custom tools (in-process MCP) — https://platform.claude.com/docs/en/agent-sdk/custom-tools
- Hooks — https://platform.claude.com/docs/en/agent-sdk/hooks
- Sessions — https://code.claude.com/docs/en/agent-sdk/sessions
- `python-pptx` — https://python-pptx.readthedocs.io/
