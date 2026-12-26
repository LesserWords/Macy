# F10 — Topic approval (gate 1)

**Status:** Done (M2-03 delivered in PR #24; M13-01 `team-collab` delegable approval delivered) · **Milestone:** M2, M13 · **Plan items:** M2-03, M13-01 · **ADRs:** 013, 029, 037 · **OpenSpec capability:** `approvals`

> **Reference:** [ADR-013](../adr/ADR-013-auth-and-approver.md) · [ADR-029](../adr/ADR-029-capability-plugins-and-switchboard.md) · [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md) · [M13 Plan](../plans/M13.md)

## User story
As the campaign creator, I approve or reject recommended topics, so only topics I chose become briefs.

## Scope
- In:
  - approve or reject with an optional note;
  - limit of `articles_per_week` approvals per run;
  - expiry of unapproved topics at the next run;
  - rejected topics excluded from later reports;
  - `topic.decided` event.
- Out: delegation, multiple approvers.

## Acceptance criteria
- **AC1** WHEN the campaign creator (an owner) approves a scored opportunity, THEN its status becomes `approved` with `decided_by` and `decided_at` set, and a `topic.decided` event is emitted. Brief generation is then queued.
- **AC2** WHEN any other user tries to approve, THEN it is refused (`Forbidden`).
- **AC3** WHEN approvals would exceed `articles_per_week` for that run, THEN the extra approval is refused with a message.
- **AC4** WHEN two approvals race on the same opportunity, THEN exactly one succeeds (guarded `UPDATE … WHERE status = 'scored'`).
- **AC5** WHEN a topic is rejected, THEN the same story (same document or a duplicate cluster) is not recommended in later runs.
- **AC6** WHEN the next run starts, THEN still-`scored` opportunities from the previous run become `expired`.
- **AC7 (`M13-01`, `ADR-037`)** WHEN a workspace enables `team-collab`, THEN any workspace `admin` or `editor` can approve or reject Gate 1 topics (stamping `decided_by`), while `viewer` callers and disabled-`team-collab` non-creator callers remain refused.
- **AC8 (`M18-06` S10, `ADR-035`, #139)** WHEN an approver approves an idea in Content Ideas with **Brief options and note**, THEN the decision stores the note and the brief uses the chosen `research_depth`, `format_slug` and `funnel_stage`. WHEN the approver clicks **Skip the rest** and confirms the count, THEN `bulk_reject_topics(run_id=…)` rejects the listed ideas of that run that are still `scored`, with one `topic.decided` event per idea that names the actor; ideas of other runs do not change. The AC2 and AC7 approver rules apply to both.
- **AC9 (#297)** WHEN Gate 1 opens without a run ID, THEN it lists the open ideas of the newest run that is not ad hoc (draft import or research ingest). It lists the ideas of an ad-hoc run only when no other run has open ideas. WHEN the quality check rejects a draft that was imported without a brief, THEN the idea of that import does not return to Gate 1.

## Data
`opportunities.status`, `decided_by`, `decided_at`, `decision_note`

## Interfaces
- `services.decide_topic(opportunity_id, approve|reject, note)`
- `POST /api/v1/ideas/{id}/decide` (`note`, `brief_options`) and `POST /api/v1/ideas/reject-rest` (`run_id`, `opportunity_ids`, `note`) → `services.bulk_reject_topics`

## Tests
| Seam | Test | E2E |
|---|---|---|
| services | Approver rule, limit, race (two connections), expiry | — |
| UI | Approve the top topic → brief queued | **J4** |
| UI | Reject → not re-recommended | **J7** |
| API + UI | Brief options, note, **Skip the rest** scoped to one run, approver rules (`tests/test_m18_06_gate1.py`, `ContentIdeas.test.tsx`) | — |

## Dependencies
F09, F01
