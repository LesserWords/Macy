# quality Delta Specification

## MODIFIED Requirements

### Requirement: Revision routing and maximum two-revision surfacing cap
The system SHALL route verdicts by `responsible_module` (`brief` → `revise_brief`, `write` → `revise_draft`, `research` or `REJECT` → reject draft and return opportunity to `'scored'` pool, except an idea that a draft import created: that idea stays decided) and stop revising at `revision = 2`, surfacing failing drafts as-is with findings (`F14 AC3`, `AC4`, `F12 AC4`, `F13 AC3`).

#### Scenario: Routing matrix dispatches brief, write, and research findings accurately
- **WHEN** `services.evaluate_and_route_draft` processes evaluator outcomes for `PASS`, `REVISION(brief)`, `REVISION(write)`, and `REVISION(research)` / `REJECT`
- **THEN** `PASS` marks `drafts.status = 'pass'` and emits `draft.awaiting_approval`; `brief` creates brief `v+1` (preserving `v`) and drafts the next revision; `write` creates `revision+1` incorporating findings; and `research` / `REJECT` marks `drafts.status = 'reject'`, `quality_reports.verdict = 'reject'`, and returns the opportunity to `'scored'` with `decided_by = NULL` freeing the weekly approval slot
- **Slice:** S2
- **Tests:** `tests/test_evaluator.py::test_routing_research_reject_returns_opportunity_to_pool_and_errors`

#### Scenario: Failing draft at revision 2 surfaces to owner without attempting revision 3
- **WHEN** a draft fails evaluation across two revision loops and reaches `revision = 2` with non-`PASS`, non-`research` findings
- **THEN** no `revision = 3` draft or extra revision brief is created, `quality_reports.verdict` records `'revision'` with full findings, `drafts.status` transitions to `'pass'` for Gate 2 review (`revision = 2` cannot move to `'revision'`), and `draft.awaiting_approval` is emitted with owner surfacing metadata
- **Slice:** S2
- **Tests:** `tests/test_evaluator.py::test_routing_write_caps_at_revision_2_and_surfaces_to_owner`

#### Scenario: Rejected import keeps its own idea decided
- **WHEN** the evaluator rejects a draft that was imported without a brief
- **THEN** the draft is rejected and the idea that the import created stays decided
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_rejected_import_does_not_reopen_its_idea`
