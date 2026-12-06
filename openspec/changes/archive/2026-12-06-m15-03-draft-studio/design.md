# Design — `M15-03` Draft Studio

## Flow

```mermaid
flowchart LR
    Open["GET /drafts/{id}"] --> Edit["PATCH /drafts/{id}\nedit_draft"]
    Edit --> Draft["status: draft"]
    Draft --> Check["POST /drafts/{id}/check\nevaluate_draft"]
    Check -->|pass| Gate2["POST /drafts/{id}/decide"]
    Check -->|revision| Fix["POST /drafts/{id}/fix\nrevise_draft"]
    Fix --> Check
    Gate2 -->|approved| Publish["POST /drafts/{id}/publish\npublish_draft"]
```

## Decisions

1. **Edit in place, then check again.** `drafts.revision` is capped at 2 for AI rewrites (`F13` AC3), so a human edit updates the latest revision's payload and does not use a revision slot. The status goes back to `draft`. `decide_draft` accepts only `pass`, so no edited text reaches Gate 2 or the publisher without a new quality report.
2. **Editable states.** `draft`, `pass`, `revision`, `reject`. `evaluating`, `approved`, `declined`, and `published` refuse edits. Only the latest revision of the brief is editable.
3. **Editable fields.** `title`, `meta_description`, `body_md`. Empty strings are refused. Claims and FAQ stay as written.
4. **Policy.** `edit_draft` is a `_WRITE` action in `ACTION_ROLES`. Routes add no role checks of their own (`ROADMAP` rule for `M15-03`).
5. **Audit.** Each edit emits `draft.edited` with the actor and the changed field names.

## Threat Model

- **Trust boundary:** browser → `engine/api` (session cookie + CSRF on writes) → `engine.services`.
- **Assets:** draft text, publish action, LLM budget.
- **Abuse cases:** a `viewer` edits, fixes, checks, or publishes → refused by the policy table; a member of workspace A edits a draft in workspace B → not found; edited text skips the quality check → `decide_draft` refuses a `draft` status.
