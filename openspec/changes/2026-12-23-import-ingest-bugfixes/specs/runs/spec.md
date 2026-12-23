# runs Delta Specification

## ADDED Requirements

### Requirement: Ad-hoc runs do not block a re-run
The re-run check SHALL ignore ad-hoc runs, which a draft import or a research ingest creates, when it looks for the latest run of the campaign.

#### Scenario: Re-run after an import or an ingest
- **WHEN** a weekly run failed and a member then imports a draft or ingests research
- **THEN** the failed run can still be re-run
- **Slice:** S2
- **Tests:** `tests/test_issues_295_299.py::test_rerun_is_allowed_after_adhoc_run`
