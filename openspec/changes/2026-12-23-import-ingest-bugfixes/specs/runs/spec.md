# runs Delta Specification

## ADDED Requirements

### Requirement: Ad-hoc runs do not block a re-run
The re-run check SHALL ignore ad-hoc runs, which a draft import or a research ingest creates, when it looks for the latest run of the campaign.

#### Scenario: Re-run after an import or an ingest
- **WHEN** a weekly run failed and a member then imports a draft or ingests research
- **THEN** the failed run can still be re-run
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_rerun_is_allowed_after_adhoc_run`

### Requirement: Status, weekly report and scoring default to the weekly run
Without a run ID, the workspace status, the weekly report and MCP scoring SHALL use the newest run that is not ad hoc. They SHALL use an ad-hoc run only when the workspace has no other run. MCP scoring SHALL still prefer a queued or running run.

#### Scenario: Ad-hoc run is newer than the weekly run
- **WHEN** a member ingests research after a weekly run
- **THEN** the workspace status, the weekly report and MCP scoring still use the weekly run
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_status_report_and_scoring_use_the_weekly_run`
