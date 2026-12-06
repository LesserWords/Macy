# approvals Delta Specification

## ADDED Requirements

### Requirement: Delegable Gate 1, Gate 2, and publishing decisions under team-collab capability
When a workspace enables the `team-collab` capability (`ADR-029`, `ADR-037`), the system SHALL authorize any workspace `admin` (`owner`) or `editor` to execute `decide_topic`, `bulk_reject_topics`, `decide_draft`, `publish_draft`, and `retry_publication` regardless of `campaign.created_by`, while preserving single-creator `ADR-013` enforcement whenever `team-collab` is disabled.

#### Scenario: Editor approves topic, approves draft, and publishes when team-collab is enabled
- **WHEN** `team-collab` is enabled on a workspace and an `editor` (different from `campaign.created_by`) calls `decide_topic`, `decide_draft`, and `publish_draft`
- **THEN** each transition succeeds atomically, stamping the `editor`'s `user_id` in `decided_by` and `events.actor_user_id` while rejecting `viewer` callers with `PermissionError`

#### Scenario: Creator-only approval lock remains enforced when team-collab is disabled
- **WHEN** `team-collab` is disabled on a workspace (Solo Pocket and legacy default) and a member other than `campaign.created_by` calls `decide_topic` or `decide_draft`
- **THEN** the call is rejected with `PermissionError`
