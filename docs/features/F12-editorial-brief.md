# F12 — Editorial brief generation

**Status:** Done (M3-02 AC1–AC4 delivered in PR #30; M3-03 Docling trial AC5 dropped with evidence in PR #31) · **Milestone:** M3 · **Plan items:** M3-02, M3-03 · **ADRs:** 002, 022 · **OpenSpec capability:** `briefing`

## User story
As an owner, each approved topic becomes a structured brief (angle, audience, search intent, outline, required facts with sources, CTA). This makes the article focused and grounded.

## Scope
- In:
  - `EditorialBrief` contract, matching the blueprint §6 fields plus `required_facts[]` with `document_id`;
  - evidence lookup from `data` and `management` sources;
  - linking the brand version used;
  - brief versioning on revision.
- Out: a brief editing UI. The owner rejects a brief at gate 2 instead.

## Acceptance criteria
- **AC1** WHEN an opportunity is approved, THEN a brief (version 1) is created and validates against `EditorialBrief`, and its `brand_profile_id` is the current brand.
- **AC2** WHEN the brief lists required facts, THEN each references an existing document in the workspace (enforced by an FK through claims later, and checked in code here).
- **AC3** WHEN evidence sources (role `data` or `management`) are relevant, THEN supporting statistics are searched for and attached as documents.
- **AC4** WHEN the evaluator routes a REVISION to `brief`, THEN a new brief version is created and the old one remains.
- **AC5** WHEN the Docling trial runs, THEN PDF statistics from at least 3 seed data sources are extracted correctly, or the trial is recorded as dropped.
- **AC6 (`M18-06` S9, `ADR-047`, #138)** WHEN a member opens the **Brief** tab of Draft Studio, THEN Studio shows the latest brief of the draft's idea (`GET /api/v1/ideas/{id}/brief`: topic, angle, audience, keyword, outline, depth, version). An `editor` or above can **Regenerate** it at a chosen depth (`regenerate_brief`) or **Revise** it with notes (`revise_brief`) through `POST /api/v1/briefs/{id}/ai-actions` (`services.run_brief_ai_action`, `editorial-pipeline`), after a cost preview (`.../ai-actions/preview`, `services.build_brief_ai_action`, no search and no LLM call). Each run adds a brief version and keeps the old ones, and needs no new Gate 1 decision. The run refuses before any search or call when the brief is not the latest version of an idea that is still approved, when notes are missing for a revision (or sent with a regeneration), or when the target is not `integrated`. `build_ai_action` and `run_ai_action` refuse the brief kinds. The CLI `brief --force` writes a new version even when the stored brief fits. A format pack that is unknown or invalid stops the brief with a message; no built-in format replaces it (#301).
- **AC7 (#329)** WHEN a stored brief names a format that no format pack has, THEN each refusal names the repair of its surface: `macy brief --force --format-slug` (CLI), `force_regenerate` with `format_slug` (MCP) or the **Brief** tab (Studio; code `BRIEF_FORMAT_UNKNOWN`). The **Brief** tab then lists the installed formats, and an `editor` or above regenerates the brief with one (`format_slug` on `regenerate_brief`). The services refuse an unknown format, and a format sent with `revise_brief`. The older draft keeps its brief: write a new draft from the new version. Each refusal says so, with the idea id on CLI and MCP. WHEN a draft with such a brief is evaluated and the latest brief of its idea has an installed format, THEN each surface says only to write a new draft from the new brief (API code `BRIEF_FORMAT_REPAIRED`). A known stored format cannot be replaced. A change of **Format** or **Research depth** closes the cost preview, and both stay fixed while a preview or run is in progress.

## Data
`briefs` (version, `brand_profile_id`, `prompt_version`, keywords, payload), `documents`

## Interfaces
- `strategy.brief(opportunity)`
- `EditorialBrief` contract

## Tests
| Seam | Test | E2E |
|---|---|---|
| LLM step | Fake LLM → valid brief; invalid `document_id` rejected | — |
| eval | Brief cases within regression cases 6–7 | — |
| UI / pipeline | Brief exists and validates after approval | **J4** |

## Dependencies
F10, F11, F03
