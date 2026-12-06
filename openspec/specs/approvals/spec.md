# approvals Specification

## Purpose
Enforces human-in-the-loop approval gates for recommended topics (Gate 1) and evaluated drafts (Gate 2).

## Requirements

### Requirement: Authorized decision gates for topics and drafts
The system SHALL require authorized approvers to approve or reject topics and drafts, enforcing weekly volume caps and guarded transitions.

#### Scenario: Topic approval triggers brief generation
- **WHEN** the campaign creator (an owner) approves a scored opportunity
- **THEN** opportunity status transitions to approved with decided_by and decided_at recorded, a topic.decided event is emitted, and brief generation is queued

#### Scenario: Unauthorized decision attempt is forbidden
- **WHEN** any user other than the campaign creator attempts to approve or reject an opportunity
- **THEN** request is rejected with a forbidden permission error

#### Scenario: Approvals capped by weekly article volume
- **WHEN** approvals for a run would exceed the campaign articles_per_week limit
- **THEN** additional approval is refused with a volume limit error

#### Scenario: Concurrent approval race resolves atomically
- **WHEN** two approval requests race on the same opportunity concurrently
- **THEN** exactly one succeeds via guarded transition and the other is refused

#### Scenario: Rejected topic excluded from future recommendations
- **WHEN** a topic is rejected
- **THEN** opportunities matching the same story or duplicate cluster are not recommended in future runs

#### Scenario: Undecided opportunities expire at next run
- **WHEN** a new run starts for a campaign
- **THEN** undecided scored opportunities from previous runs transition to expired status

### Requirement: Gate 2 draft review queue and decision transitions
The system SHALL surface passed or max-revised drafts with `draft.awaiting_approval` events, enforce campaign-creator ownership on `decide_draft`, emit `draft.decided` atomically, and prevent declined stories from future recommendation.

#### Scenario: Draft surfaced to review queue on PASS or after max 2 revisions
- **WHEN** a draft passes evaluation or reaches `revision = 2` with non-reject findings
- **THEN** a `draft.awaiting_approval` event is emitted idempotently and the draft appears in `list_draft_reviews`

#### Scenario: Campaign creator approves draft and queues publishing
- **WHEN** the campaign creator (an owner) approves a `pass` draft via `services.decide_draft`
- **THEN** `drafts.status` transitions atomically to `approved` with `decided_by` and `decided_at` stamped, and a `draft.decided` event with `publish_queued = true` is emitted in the same transaction

#### Scenario: Owner declines draft with note and excludes story from future runs
- **WHEN** the campaign creator declines a `pass` draft with an optional note
- **THEN** `drafts.status` transitions to `declined` with `decision_note` recorded, `draft.decided` (`publish_queued = false`) is emitted, and later runs mark matching stories/clusters as non-recommended

#### Scenario: Non-approver refused and concurrent draft race resolves atomically
- **WHEN** a non-creator or non-owner calls `decide_draft`, or two connections race on the same `pass` draft
- **THEN** the non-approver is refused with `PermissionError` and exactly one concurrent decision succeeds via the guarded `WHERE status = 'pass'` update

### Requirement: Bilingual draft review interface with provenance and telemetry
The Admin UI SHALL render reviewable drafts with Markdown content, claim-to-source provenance metadata, evaluator findings, revision history, cost breakdown, and Approve/Decline actions in `pt-BR` and `en-US` (`F15 AC2`, `F19`).

#### Scenario: Review view renders Markdown, claim sources, findings, revision history, and cost
- **WHEN** an owner opens the Draft Review screen in `pt-BR` or `en-US`
- **THEN** each reviewable draft displays rendered Markdown (`title`, `meta_description`, `slug`, `body_md`, `faq`, `cta`), claim rows with source title, URL, publication date and `date_status`, deterministic checks and evaluator findings, revision history across revisions `0..2`, and stage cost breakdown

#### Scenario: Offline E2E journeys J5 through J7 verify draft evaluation, approve, and decline flows
- **WHEN** the offline E2E journeys run against `app.py` with `FakeLLM` and test Postgres
- **THEN** J5 surfaces an evaluated draft in the review queue, J6 approves it with UI confirmation and DB persistence, and J7 declines it with a note and verifies story exclusion

### Requirement: Delegable Gate 1, Gate 2, and publishing decisions under team-collab capability
When a workspace enables the `team-collab` capability (`ADR-029`, `ADR-037`), the system SHALL authorize any workspace `admin` (`owner`) or `editor` to execute `decide_topic`, `bulk_reject_topics`, `decide_draft`, `publish_draft`, and `retry_publication` regardless of `campaign.created_by`, while preserving single-creator `ADR-013` enforcement whenever `team-collab` is disabled.

#### Scenario: Editor approves topic, approves draft, and publishes when team-collab is enabled
- **WHEN** `team-collab` is enabled on a workspace and an `editor` (different from `campaign.created_by`) calls `decide_topic`, `decide_draft`, and `publish_draft`
- **THEN** each transition succeeds atomically, stamping the `editor`'s `user_id` in `decided_by` and `events.actor_user_id` while rejecting `viewer` callers with `PermissionError`

#### Scenario: Creator-only approval lock remains enforced when team-collab is disabled
- **WHEN** `team-collab` is disabled on a workspace (Solo Pocket and legacy default) and a member other than `campaign.created_by` calls `decide_topic` or `decide_draft`
- **THEN** the call is rejected with `PermissionError`

### Requirement: Scalable Gate 1 theme-decision shortlist UX for 5 to 30 candidates
The Admin UI Gate 1 Opportunity Report SHALL display up to `30` candidate themes with clear pool-progress feedback (`Found X / Target N`), auto-widening or partial-cap status indicators, client-side filtering (`All`, `Recommended`, `Already Covered`, `Approved`, `Rejected`), a `Hide already covered` toggle, compact expandable theme rows, a per-theme `research_depth` override selector beside **Approve & Brief**, and a **Bulk Reject** action in both `pt-BR` and `en-US`.

#### Scenario: Gate 1 displays progress status, filters, depth override, and bulk reject for large theme pools
- **WHEN** an owner opens Gate 1 for a run targeting `25` candidate themes in `pt-BR` or `en-US`
- **THEN** the UI shows `Found X / Target 25`, allows filtering out `Already Covered` items, lets the owner override `research_depth` (`shallow | standard | deep`) when approving a chosen theme, and lets the owner reject unselected scored themes in bulk

#### Scenario: Bulk reject marks only eligible remaining themes under creator authorization
- **WHEN** an authorized campaign creator triggers **Bulk Reject** on remaining undecided topics (or selected items)
- **THEN** matching pending opportunities transition atomically to `rejected` via `services`, preventing unauthorized users from performing bulk mutations

### Requirement: Human draft edits return to the quality check
`edit_draft` SHALL let an `admin` or `editor` change `title`, `meta_description`, or `body_md` on the latest revision of a draft in status `draft`, `pass`, `revision`, or `reject`. It SHALL set the status to `draft` and emit `draft.edited`, so Gate 2 needs a new passing quality report (`F15`, `ADR-037`).

#### Scenario: Edit sends a passed draft back to the check
- **WHEN** an `editor` edits the body of a `pass` draft
- **THEN** the payload changes, the status is `draft`, `draft.edited` names the changed fields, and `decide_draft` refuses the draft until it passes again
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_edit_returns_draft_to_quality_check`

#### Scenario: Final or older drafts refuse edits
- **WHEN** the draft is `approved`, `published`, `declined`, or `evaluating`, or is not the latest revision, or a field is empty
- **THEN** `edit_draft` refuses and the draft does not change
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_edit_refuses_final_older_or_empty`
