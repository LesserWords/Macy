# F15 — Draft review and approval (gate 2)

**Status:** Done (M4-04 AC1–AC5 & M13-01 `team-collab` delegable approval delivered) · **Milestone:** M4, M13 · **Plan items:** M4-04, M13-01, M18-06 · **ADRs:** 013, 014, 029, 037 · **OpenSpec capability:** `approvals`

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
- **AC10 (`M18-06` S6, #135)** WHEN an approver chooses **Decline** in Draft Studio and writes a note, THEN `POST /drafts/{id}/decide {decision: "declined", note}` declines the draft, stores the note in `decision_note`, and `GET /drafts/{id}` returns it. WHEN an editor chooses **Quick check (free)**, THEN `POST /drafts/{id}/check {deterministic_only: true}` runs only the deterministic checks and makes no LLM call; **Full check** runs the paid rubric and the editorial review as before. A Quick check that passes moves the draft to `pass` with no rubric score and no review notes (stored as `deterministic` / `deterministic:v1`); Studio labels it **Quick check only — no AI review**. This is intended, because the human still decides at Gate 2. The decision note is limited to 2000 characters.
- **AC11 (`M18-06` S6, #135)** WHEN a member chooses **Re-verify claims**, THEN `POST /drafts/{id}/verify-claims {preview: true}` (`services.preview_verify_claims`, any member, `editorial-pipeline`) returns the claim count and a rough cost with no LLM call: the average paid `verify_claims` spend per draft over 90 days of `usage_ledger` (a draft re-verified twice counts both), or `null` (cost unknown) with no history, and `cost_tracked`. Without `preview`, an editor runs `services.verify_claims` for the draft and Studio shows each claim's verdict. `GET /drafts/{id}` returns `cost: {run_usd, draft_usd}` and `publication`. `run_usd` is the whole run that wrote the draft (every article of that run); `draft_usd` is the part tagged to this draft (its re-checks), which the run cost already includes. The sticky bar shows both, and a link to the URL once the publication status is `published`.
- **AC-S14 (`M18-06` S14, `ADR-034`, #143)** WHEN an `admin` or `editor` imports a Markdown draft in Studio (`POST /api/v1/drafts/import`), THEN it becomes a new draft revision with `prompt_version = external-import:v1`, gets the deterministic quality check by default and waits at Gate 2 like any other draft; `adapt: true` runs `adapt_draft_for_workspace` first. The adapt rewrite and the LLM judge (`deterministic_only: false`) refuse at the campaign monthly cap (and, for the judge on an existing brief, at that brief's run cap) before any write; the CLI and MCP import and adapt share these services, so they refuse at the cap too. The route reads no files, limits the body to 200,000 characters, accepts only the `blog-short`, `blog` and `blog-long` formats, and refuses `adapt` with a `brief_id` (an adapted draft gets its own brief); a `viewer` is refused. Importing without a `brief_id` is the member's Gate 1 decision and emits `topic.decided` with `actor_user_id` (ADR-034); a failed adapt rewrite leaves no source documents.
- **AC12 (`M18-06` S3a, `ADR-047`, #132)** WHEN a member previews a Send to AI action on a draft (`POST /api/v1/drafts/{id}/ai-actions/preview`: `apply_findings`, `change_request`, `improve`, `simplify`, `seo_optimize`, `adapt_brand`), THEN Macy returns the full prompt (the `rewrite_draft` template, a blank line, `Input:` and the JSON input built from the saved draft, the chosen stored findings or passage, the instructions, the brief summary and the brand rules), the server SHA-256 of the saved body, an estimate in US$ (prompt and draft JSON tokens, reasoning not counted) from the workspace's paid `write` calls of the last 90 days (or `unknown`, or `not_tracked` when the `llm` app reports no costs), and the budget left this month. The preview makes no LLM call and changes nothing; a `viewer` may preview, and only an `editor` or above may save the result as an edit (AC7). In Studio, **Change this passage** on a finding and **Change selected text** on a selection in the reading view open **Make a change I describe** on that passage; when the saved body no longer holds it, Studio asks to choose again or use **Whole draft** (#200).
- **AC13 (`M18-06` S4, `ADR-047`, #133)** WHEN an `editor` or above runs a Send to AI action with `target: integrated` (`POST /api/v1/drafts/{id}/ai-actions`, `services.run_ai_action`), THEN Macy sends the AC12 prompt to the workspace `llm`, writes one `usage_ledger` row, and returns a proposal (title, search description, body) with the hash of the body it read. The draft, its revision and its status do not change. The run is refused before any LLM call when the draft is `approved`, `evaluating`, `published` or `declined`, when it is not the latest revision (#205), when the estimate is `unknown` or `not_tracked` and `confirm_unknown_cost` is not set, or when month spend plus 1.5 × the estimate reaches the monthly cap (`F17` AC7). **Accept** sends `PATCH /drafts/{id}` with `base_body_sha256` and `ai_action {kind, target}`: a body saved since returns `409 DRAFT_CHANGED` and nothing changes, also when the save lands between the read and the guarded `UPDATE` (#205), and `draft.edited` records `ai_action` marked `unverified` (client metadata until S15). `POST /drafts/{id}/fix` is removed.
- **AC14 (`M18-06` S5, `ADR-047`, #134)** WHEN an `editor` or above runs a Send to AI action with `target: local`, THEN Macy sends the AC12 prompt to the workspace `llm_local` app only (`ollama` or `openai_compat`, on a loopback or private address; a non-loopback private host needs `free_local`), writes one `usage_ledger` row with vendor `custom` and cost US$ 0, and returns a proposal like AC13. It needs no cost confirmation and no cap projection. WHEN `llm_local` is not set, or its address is not local at call time, THEN the action fails with a validation error before any LLM call, with no ledger row and no fallback to `llm`. `GET /drafts/{id}` reports `has_llm_local` so Studio can show **Local AI** as **Not set up**.

- **AC15 (`M18-06` S9, #138)** WHEN an `editor` or above chooses **Write draft** in the **Brief** tab, THEN Studio shows the estimate (`POST /api/v1/briefs/{id}/write` with `preview: true`) and, after **Write now**, `services.write_brief_draft` writes a draft from the latest brief version. A replaced version is refused, and so is an unknown cost without **Send without an estimate**. Writing adds one draft version of the idea: when the idea has used all its draft versions, the preview and the write are refused with a plain reason. The quality check stays a separate Studio step.
- **AC16 (`M18-06` S15, `ADR-047`, #144)** WHEN a chat app connected over MCP calls `macy_propose_draft_edit`, THEN Macy stores the edit in `ai_proposals` and the draft, its revision and its status stay as they are. Draft Studio lists the pending proposals with a diff; an `editor` or above chooses **Accept** (once only, through the inline edit, so the draft returns to `draft` and needs a new check, and `draft.edited` names the `proposal_id`) or **Discard**. A proposal made on an older text shows **Based on an older version**, and **Accept anyway** is needed. A `viewer` sees the inbox but cannot accept or discard. Title and description are not part of the stale check: only the body hash and the revision are.

## Data
`drafts.status`, `decided_by`, `decided_at`, `decision_note`, `events` (`draft.awaiting_approval`, `draft.decided`, `draft.edited`)

## Interfaces
- `services.produce_and_evaluate_draft(workspace_id, brief_id, user_id, offline=...)`
- `services.edit_draft(workspace_id, draft_id, user_id, changes)`
- `services.list_draft_reviews(workspace_id, user_id, include_decided=...)`
- `services.get_draft_review_bundle(workspace_id, draft_id, user_id)`
- `services.decide_draft(workspace_id, draft_id, decision, user_id, note=...)`
- `services.preview_verify_claims(workspace_id, draft_id, user_id)` and `services.verify_claims(workspace_id, user_id, draft_id=...)`
- `services.propose_draft_edit`, `list_ai_proposals`, `accept_ai_proposal`, `discard_ai_proposal`; REST `GET /api/v1/drafts/{id}/ai-proposals`, `POST …/ai-proposals/{pid}/accept {confirm_stale}` and `…/discard`
- REST: `POST /api/v1/drafts/{id}/check {deterministic_only}`, `POST /api/v1/drafts/{id}/verify-claims {preview}`

## Tests
| Seam | Test | E2E |
|---|---|---|
| services / DB | Approver rule (`F15 AC5`), guarded race (`tests/test_draft_review.py`), declined-story exclusion (`F15 AC4`), tenant scoping (`tests/test_tenant_scoping.py`) | — |
| UI (`pt-BR` / `en-US`) | Review bundle, Markdown preview, claim provenance, findings, history, cost, approve (`F15 AC1–AC3`) | **J5**, **J6** (`tests/test_journey_j5_j6_j7_draft_review.py`) |
| UI (`pt-BR` / `en-US`) | Decline with note & future topic exclusion (`F15 AC4`) | **J7** (`tests/test_journey_j5_j6_j7_draft_review.py`) |
| API / UI | Decline note, Quick check, Re-verify preview, cost and publication (`F15 AC10–AC11`): `tests/test_m18_06_gate2.py`, `web/src/__tests__/DraftStudioGate2.test.tsx` | **J-STUDIO** Quick check (`tests/e2e/test_marketing_studio_e2e.py`) |

## Dependencies
F14
