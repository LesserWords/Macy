# runs Delta Specification

## ADDED Requirements

### Requirement: Ad-hoc runs do not block a re-run
The re-run check SHALL ignore ad-hoc runs, which a draft import or a research ingest creates, when it looks for the latest run of the campaign.

#### Scenario: Re-run after an import or an ingest
- **WHEN** a weekly run failed and a member then imports a draft or ingests research
- **THEN** the failed run can still be re-run
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_rerun_is_allowed_after_adhoc_run`

### Requirement: Status and weekly report default to the weekly run
Without a run ID, the workspace status and the weekly report SHALL use the newest run that is not ad hoc. They SHALL use an ad-hoc run only when the workspace has no other run.

#### Scenario: Ad-hoc run is newer than the weekly run
- **WHEN** a member ingests research after a weekly run
- **THEN** the workspace status and the weekly report still use the weekly run
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_status_and_report_use_the_weekly_run`

### Requirement: Scoring without a run ID never restarts a stopped run
Without a run ID, MCP scoring SHALL use a queued or running run, or else the newest run of any kind. When that run is failed or blocked, scoring SHALL refuse, leave the run unchanged, and name the re-run and the `run_id` argument as the ways to continue.

#### Scenario: Ingest while a weekly run is active
- **WHEN** a member ingests research while a weekly run is queued or running and then scores without a run ID
- **THEN** scoring uses the weekly run
- **Slice:** S5
- **Tests:** `tests/test_issues_295_299.py::test_scoring_prefers_an_active_run`

#### Scenario: Ingest after a weekly run that ended
- **WHEN** a member ingests research after a completed or failed weekly run and then scores without a run ID
- **THEN** scoring uses the run of the ingest, and the weekly run and its ideas do not change
- **Slice:** S5
- **Tests:** `tests/test_issues_295_299.py::test_scoring_after_an_ingest_scores_the_ingest`

#### Scenario: The newest run is failed or blocked
- **WHEN** a member scores without a run ID and the newest run is failed or blocked
- **THEN** scoring refuses and the run keeps its status
- **Slice:** S5
- **Tests:** `tests/test_issues_295_299.py::test_scoring_refuses_a_stopped_run_without_its_id`

### Requirement: An ad-hoc run belongs to the active campaign
An ad-hoc run SHALL belong to the newest active campaign of the workspace, the same campaign that the monthly cap uses. It SHALL use another campaign only when none is active.

#### Scenario: A newer campaign is paused
- **WHEN** the newest campaign is paused and a member imports a draft or ingests research
- **THEN** the run belongs to the active campaign and has its run cap
- **Slice:** S7
- **Tests:** `tests/test_issues_295_299.py::test_adhoc_run_uses_the_active_campaign`
