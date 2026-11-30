# tooling Delta Specification

## ADDED Requirements

### Requirement: CLI weekly research and briefing commands accept theme count and depth overrides
The `macy` CLI SHALL expose `--themes <5..30>` and `--depth <shallow|standard|deep>` on `macy run-week`, and `--depth <shallow|standard|deep>` on `macy brief <topic_id>`, validating bounds fail-fast (exit code `2`) and supporting both Postgres-backed and `--stateless` runs.

#### Scenario: CLI accepts valid theme count and depth overrides and rejects out-of-range inputs
- **WHEN** an operator executes `macy run-week --themes 25 --depth shallow` and later `macy brief <topic_id> --depth deep` (with or without `--stateless`)
- **THEN** discovery runs with a `25`-theme snippet-only pool and briefing uses `deep` hydration + evidence sweep without altering campaign defaults, whereas `--themes 4` or `--themes 31` exits with code `2`
