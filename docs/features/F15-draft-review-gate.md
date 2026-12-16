# F15 — Draft review and approval (gate 2)

**Status:** Done (M4-04 AC1–AC5 & M13-01 `team-collab` delegable approval delivered) · **Milestone:** M4, M13 · **Plan items:** M4-04, M13-01 · **ADRs:** 013, 014, 029, 037 · **OpenSpec capability:** `approvals`

> **Reference:** [ADR-013](../adr/ADR-013-auth-and-approver.md) · [ADR-014](../adr/ADR-014-admin-ui-and-services.md) · [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md) · [M13 Plan](../plans/M13.md)

## User story
As the campaign creator, I review each draft next to its sources and the evaluator's findings, then approve or decline it.

## Scope
- In:
  - review screen (rendered Markdown, claim → source table with links and dates, findings, revision history, cost);
  - approve or decline with a note;
  - `draft.awaiting_approval` and `draft.decided` events.
- Out: a rich-text editor. Draft Studio (`M15-03`) edits title, meta description, and Markdown body as plain text.

## Acceptance criteria
- **AC1** WHEN a draft reaches PASS, or is surfaced after 2 revisions, THEN a `draft.awaiting_approval` event is emitted and the draft appears in the review queue.
- **AC2** WHEN the owner opens the draft, THEN each claim shows its source title, URL, publication date and date status.
- **AC3** WHEN the campaign creator approves, THEN the status becomes `approved`, a `draft.decided` event is emitted, and publishing is queued.
- **AC4** WHEN the owner declines, THEN the status becomes `declined` with a note, and the topic is not re-recommended.
- **AC5** WHEN a non-approver tries to decide, THEN it is refused.
- **AC6 (`M13-01`, `ADR-037`)** WHEN a workspace enables `team-collab`, THEN any workspace `admin` or `editor` can approve/decline Gate 2 drafts and trigger publishing, while `viewer` callers are refused.
- **AC7 (`M15-03`)** WHEN an `admin` or `editor` edits the title, meta description, or body of the latest revision, THEN the status returns to `draft`, a `draft.edited` event names the changed fields, and the draft needs a new passing quality check before Gate 2.
- **AC8 (`M18-02`)** WHEN the owner opens a reviewed draft, THEN the **Findings** tab lists the reviewer's human-input notes: what only the owner can add, such as a real case, a quote or the company's own figures.
- **AC9 (`M18-06` S2, `ADR-048`)** WHEN a member opens a draft in **Draft Studio**, THEN `GET /api/v1/drafts/{id}` returns the review findings with severity, route (`responsible_module`) and `quote`, and the **Findings** tab lists quality and review findings. **Show in text** scrolls to the quoted passage and highlights it; the lettered marker in the text opens its finding. A finding whose quote is no longer in the text stays listed and says **Not found in the text**.
- **AC-S14 (`M18-06` S14, `ADR-034`, #143)** WHEN an `admin` or `editor` imports a Markdown draft in Studio (`POST /api/v1/drafts/import`), THEN it becomes a new draft revision with `prompt_version = external-import:v1`, gets the deterministic quality check by default and waits at Gate 2 like any other draft; `adapt: true` runs `adapt_draft_for_workspace` first. The adapt rewrite and the LLM judge (`deterministic_only: false`) refuse at the campaign monthly cap (and, for the judge on an existing brief, at that brief's run cap) before any write; the CLI and MCP import and adapt share these services, so they refuse at the cap too. The route reads no files, limits the body to 200,000 characters, accepts only the `blog-short`, `blog` and `blog-long` formats, and refuses `adapt` with a `brief_id` (an adapted draft gets its own brief); a `viewer` is refused. Importing without a `brief_id` is the member's Gate 1 decision and emits `topic.decided` with `actor_user_id` (ADR-034); a failed adapt rewrite leaves no source documents.
- **AC10 (`M18-06` S3a, `ADR-047`, #132)** WHEN a member previews a Send to AI action on a draft (`POST /api/v1/drafts/{id}/ai-actions/preview`: `apply_findings`, `change_request`, `improve`, `simplify`, `seo_optimize`, `adapt_brand`), THEN Macy returns the full prompt (the `rewrite_draft` template, a blank line, `Input:` and the JSON input built from the saved draft, the chosen stored findings or passage, the instructions, the brief summary and the brand rules), the server SHA-256 of the saved body, an estimate in US$ from the workspace's paid `write` calls of the last 90 days (or `unknown`, or `not_tracked` when the `llm` app reports no costs), and the budget left this month. The preview makes no LLM call and changes nothing; a `viewer` may preview, and only an `editor` or above may save the result as an edit (AC7).

## Data
`drafts.status`, `decided_by`, `decided_at`, `decision_note`, `events` (`draft.awaiting_approval`, `draft.decided`, `draft.edited`)

## Interfaces
- `services.produce_and_evaluate_draft(workspace_id, brief_id, user_id, offline=...)`
- `services.edit_draft(workspace_id, draft_id, user_id, changes)`
- `services.list_draft_reviews(workspace_id, user_id, include_decided=...)`
- `services.get_draft_review_bundle(workspace_id, draft_id, user_id)`
- `services.decide_draft(workspace_id, draft_id, decision, user_id, note=...)`

## Tests
| Seam | Test | E2E |
|---|---|---|
| services / DB | Approver rule (`F15 AC5`), guarded race (`tests/test_draft_review.py`), declined-story exclusion (`F15 AC4`), tenant scoping (`tests/test_tenant_scoping.py`) | — |
| UI (`pt-BR` / `en-US`) | Review bundle, Markdown preview, claim provenance, findings, history, cost, approve (`F15 AC1–AC3`) | **J5**, **J6** (`tests/test_journey_j5_j6_j7_draft_review.py`) |
| UI (`pt-BR` / `en-US`) | Decline with note & future topic exclusion (`F15 AC4`) | **J7** (`tests/test_journey_j5_j6_j7_draft_review.py`) |

## Dependencies
F14
