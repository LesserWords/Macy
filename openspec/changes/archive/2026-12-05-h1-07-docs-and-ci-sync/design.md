# Design — `H1-07` Docs & Web CI Sync

> **Reference:** [H1 plan](../../../../docs/plans/H1.md#h1-07) · [ADR-036](../../../../docs/adr/ADR-036-marketing-studio-react-fastapi.md) · [ADR-039](../../../../docs/adr/ADR-039-turnkey-team-deployment.md) · issue #38

- The ADR-039 test counts `services` in `infra/compose.team.yaml` and checks that the Tier 2 row names each one, so the table fails CI when the stack changes.
- The web job uses `setup-node` npm cache keyed on `web/package-lock.json`; no new tooling.

## Red Evidence

```text
FAILED test_ci_runs_web_typecheck_and_tests
FAILED test_adr_039_team_tier_counts_the_team_compose_services
FAILED test_adr_036_names_the_frontend_stack_in_use
FAILED test_finished_openspec_changes_are_archived[m12, m15-02]
FAILED test_m15_status_is_in_progress
```
