# approvals Delta Specification

## ADDED Requirements

### Requirement: Ad-hoc runs do not hide the weekly ideas
Without a run ID, Gate 1 SHALL list the open ideas of the newest run that is not ad hoc. It SHALL use an ad-hoc run only when no other run has open ideas.

#### Scenario: Both kinds of run have open ideas
- **WHEN** an ad-hoc run is newer than a weekly run and both have open ideas
- **THEN** Gate 1 lists the weekly ideas
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_gate1_prefers_the_weekly_run`

#### Scenario: Only an ad-hoc run has open ideas
- **WHEN** no other run has open ideas
- **THEN** Gate 1 lists the ideas of the ad-hoc run
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_gate1_falls_back_to_the_adhoc_run`

#### Scenario: Ideas of an ad-hoc run by run ID
- **WHEN** a client lists Gate 1 with the run ID of an ad-hoc run while weekly ideas are open
- **THEN** Gate 1 lists the ideas of that run
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_gate1_lists_an_adhoc_run_by_its_id`

### Requirement: A rejected imported draft keeps its idea decided
When the quality check rejects a draft that was imported without a brief, the idea that the import created SHALL stay decided and SHALL NOT return to Gate 1.

#### Scenario: Imported draft is rejected
- **WHEN** the quality check rejects an imported draft
- **THEN** Gate 1 still lists the weekly ideas and the imported idea is not open
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_rejected_import_does_not_reopen_its_idea`
