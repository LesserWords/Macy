# tooling Specification

## Purpose
Enforces automated quality, security, complexity, architecture, coverage, and specification gates across local pre-commit and CI workflows.

## Requirements

### Requirement: Single quality-gate entry point
The repository SHALL provide `scripts/check.sh` that runs every enabled quality gate and exits non-zero if any gate fails. Pre-commit and CI SHALL use the same gate definitions.

#### Scenario: Gates pass on clean code
- **WHEN** `scripts/check.sh` runs on code that satisfies lint, format, type and spec rules
- **THEN** it exits with status 0

#### Scenario: A gate fails
- **WHEN** any gate reports a violation
- **THEN** `scripts/check.sh` exits non-zero and CI marks the `check` job as failed

### Requirement: Secrets are blocked before commit
The repository SHALL run gitleaks on every commit and in CI.

#### Scenario: Planted token
- **WHEN** a staged file contains a credential pattern such as a GitHub personal access token
- **THEN** the gitleaks hook reports the leak and the commit is blocked

### Requirement: Spec changes are validated
CI SHALL run `openspec validate --all --strict` on every pull request.

#### Scenario: Malformed change
- **WHEN** a change's spec delta lacks a scenario for a requirement
- **THEN** validation fails and the `openspec-validate` job fails

### Requirement: Cognitive complexity, dead code, duplication, and boundary gates
`scripts/check.sh` and CI SHALL enforce cognitive complexity (`complexipy` ≤ 15), dead code detection (`vulture` with `min_confidence = 60` and `vulture_whitelist.py`), copy-paste detection (`jscpd` 0 % threshold / 0 new clones with minimum 50 tokens), and module import contracts (`import-linter`).

#### Scenario: Static analysis gates pass on clean codebase
- **WHEN** `scripts/check.sh` runs on code with cognitive complexity ≤ 15, no unused symbols at ≥ 60 % confidence, 0 token clones (≥ 50 tokens), and valid import boundaries
- **THEN** `complexipy`, `vulture`, `jscpd`, and `lint-imports` each exit with status 0

#### Scenario: Static analysis gate blocks a violation
- **WHEN** code introduces a function exceeding complexity limits, an unwhitelisted unused function, a duplicated block above threshold, or a forbidden/cyclic import
- **THEN** the corresponding gate exits non-zero and names the offending symbol or file

### Requirement: Branch coverage, diff coverage, and deterministic property testing
The test suite SHALL enforce ≥ 90 % overall branch coverage via `pytest-cov`, 100 % diff coverage on changed lines via `diff-cover`, and a deterministic Hypothesis `ci` profile (`derandomize=True`).

#### Scenario: Coverage gates pass on tested changes
- **WHEN** `pytest` and `diff-cover` run on changes where ≥ 90 % of branches and 100 % of modified lines in `engine/` are covered
- **THEN** both coverage commands exit with status 0 and emit `coverage.xml` and `artifacts/coverage.json`

#### Scenario: Untested changed line fails diff-cover
- **WHEN** a changed line in `engine/` is not executed by any test
- **THEN** `diff-cover` exits non-zero reporting < 100 % diff coverage

#### Scenario: Hypothesis CI profile is deterministic
- **WHEN** tests run under the `ci` Hypothesis profile
- **THEN** Hypothesis executes with `derandomize=True` so property tests are reproducible across runs

### Requirement: CRAP-style hotspot report and trend artefacts
The repository SHALL provide a hotspot script that combines per-function complexity and line/branch coverage into a CRAP-style score, ranks the top 10 hotspots, and writes JSON trend artefacts for CI upload.

#### Scenario: Hotspot score calculation and ranking
- **WHEN** the hotspot script reads complexity and coverage JSON reports
- **THEN** it computes `CRAP(m) = comp(m)^2 * (1 - cov(m))^3 + comp(m)` for each function, writes the ranked top-10 JSON report, and exits with status 0

### Requirement: Live E2E test suite and nightly workflow
The repository SHALL provide a live E2E test suite executing journeys J0 through J4 against staging, with a budget guard fixture that aborts the suite if spend exceeds the campaign cap, 1 retry, failure trace and screenshot capture, and a nightly GitHub Actions workflow (`e2e-live.yml`).

#### Scenario: Live E2E suite verifies user journeys J0 through J4
- **WHEN** the live E2E suite runs against an active application instance
- **THEN** it executes authentication (J0), campaign configuration and language toggle (J1), source management (J2), pipeline execution with report generation (J3), and topic approval (J4)

#### Scenario: Budget overrun aborts the test suite
- **WHEN** the cumulative spend during a live test run exceeds the campaign spend cap
- **THEN** the budget guard fixture raises an error and fails the suite immediately

#### Scenario: Forced failure retains trace and screenshot artefacts
- **WHEN** a test in the live E2E suite encounters a failure
- **THEN** Playwright retains trace archives and screenshots in the results directory for diagnostic upload

#### Scenario: Workflow provides nightly cron and manual dispatch
- **WHEN** `.github/workflows/e2e-live.yml` is parsed
- **THEN** it defines a scheduled cron at 03:00 UTC and a `workflow_dispatch` trigger with artifact upload on failure

### Requirement: MCP package enforces services-only import contract
`import-linter` SHALL forbid `engine.mcp` from importing `engine.db` (directly or transitively through non-service helpers), matching `engine.cli` and `app.py` (`ADR-014`, `ADR-027`).

#### Scenario: Direct or transitive DB import inside engine.mcp is blocked
- **WHEN** `uv run lint-imports` runs via `scripts/check.sh` or CI
- **THEN** `engine.mcp` satisfies `"MCP imports services and contracts only"` (`forbidden_modules = ["engine.db"]`), and introducing an `import engine.db` in `engine/mcp/` causes `lint-imports` to exit non-zero

### Requirement: Multi-mode CLI parity for pass-by-value brand adaptation
`engine/cli.py` SHALL expose `macy adapt-draft` under `core-compliance` supporting both DB-backed target workspace adaptation (`--workspace`) and zero-DB stateless adaptation (`--stateless --brand-fixture --industry-pack`) with optional `--output` Markdown export and `--json` telemetry (`ADR-034`).

#### Scenario: CLI adapts draft deterministically in stateless mode and writes Markdown output
- **WHEN** `macy adapt-draft --file <draft.md> --stateless --brand-fixture <yaml> --industry-pack <slug> --offline --output <out.md> --json` runs
- **THEN** it SHALL adapt the draft cleanly with zero database queries, write `adapted_markdown` to `<out.md>`, and emit structured JSON exiting `0`

### Requirement: CLI workspace invite management subcommands
The `macy` CLI SHALL provide `macy invite create`, `macy invite list`, and `macy invite revoke` subcommands delegating to `engine.services` (`ADR-037`).

#### Scenario: CLI creates, lists, and revokes workspace invites
- **WHEN** an operator runs `macy invite create --workspace <slug> --email <email> --role editor`, `macy invite list --workspace <slug>`, and `macy invite revoke <id> --workspace <slug>`
- **THEN** the invite is created (returning the one-time token), listed without raw token secrets, and marked revoked with exit code `0`

### Requirement: CLI weekly research and briefing commands accept theme count and depth overrides
The `macy` CLI SHALL expose `--themes <5..30>` and `--depth <shallow|standard|deep>` on `macy run-week`, and `--depth <shallow|standard|deep>` on `macy brief <topic_id>`, validating bounds fail-fast (exit code `2`) and supporting both Postgres-backed and `--stateless` runs.

#### Scenario: CLI accepts valid theme count and depth overrides and rejects out-of-range inputs
- **WHEN** an operator executes `macy run-week --themes 25 --depth shallow` and later `macy brief <topic_id> --depth deep` (with or without `--stateless`)
- **THEN** discovery runs with a `25`-theme snippet-only pool and briefing uses `deep` hydration + evidence sweep without altering campaign defaults, whereas `--themes 4` or `--themes 31` exits with code `2`

### Requirement: CI checks the web SPA
CI SHALL install, type-check, and test `web/` on every push and pull request (`ADR-036`, `F19`).

#### Scenario: Type error in the SPA
- **WHEN** a change adds a TypeScript error under `web/src`
- **THEN** the `web` CI job fails
- **Tests:** `tests/test_h1_07_docs_and_ci_sync.py::test_ci_runs_web_typecheck_and_tests`

#### Scenario: Docs drift from the Team stack
- **WHEN** `infra/compose.team.yaml` gains or loses a service and ADR-039 is not updated
- **THEN** `test_adr_039_team_tier_counts_the_team_compose_services` fails
- **Tests:** `tests/test_h1_07_docs_and_ci_sync.py::test_adr_039_team_tier_counts_the_team_compose_services`

### Requirement: Test suite uses only an explicit test database
The test suite SHALL resolve every database URL from the single `TEST_DATABASE_URL` setting (with optional per-role overrides), SHALL refuse to run when a resolved database name does not end in `_test`, and SHALL NOT contain a hardcoded developer database address (`ADR-018`, `F20`).

#### Scenario: Non-test database is refused
- **WHEN** `TEST_DATABASE_URL` or a role override names a database that does not end in `_test`
- **THEN** the pytest session stops before collection with a message naming the database
- **Tests:** `tests/test_h2_01_test_db_isolation.py::test_resolver_refuses_databases_not_named_test`, `tests/test_h2_01_test_db_isolation.py::test_session_stops_before_collection_on_a_non_test_database`

#### Scenario: Unset setting never reaches a real database
- **WHEN** `TEST_DATABASE_URL` is unset
- **THEN** every database URL points to an unreachable test address and database fixtures fail with a setup message
- **Tests:** `tests/test_h2_01_test_db_isolation.py::test_unset_setting_points_every_url_at_an_unreachable_test_address`

#### Scenario: No hardcoded developer database
- **WHEN** a test file contains the default developer database address
- **THEN** the isolation test fails
- **Tests:** `tests/test_h2_01_test_db_isolation.py::test_no_test_file_hardcodes_the_developer_database`

### Requirement: Auth-check stubs in tests need a reasoned allowlist entry
The test suite SHALL fail when a test patches a guarded auth function (`require_member`, `_execute_require_member`, `require_role`, `_authorize`, `authenticate_local_user`, `verify_user_mcp_token`, `verify_oauth_access_token`, `load_oauth_authorization_code`, `load_oauth_refresh_token`) without an `ALLOWLIST` entry that gives a reason, and SHALL fail on stale entries (`ADR-018`, `F01`).

#### Scenario: New stub without entry
- **WHEN** a test patches `_authorize` and has no `ALLOWLIST` entry
- **THEN** `test_every_security_stub_is_allowlisted` fails and names the test
- **Tests:** `tests/test_h2_03_security_stub_guard.py::test_every_security_stub_is_allowlisted`

#### Scenario: Stale entry
- **WHEN** an `ALLOWLIST` entry names a test that no longer stubs a guarded function
- **THEN** `test_allowlist_entries_are_live_and_reasoned` fails
- **Tests:** `tests/test_h2_03_security_stub_guard.py::test_allowlist_entries_are_live_and_reasoned`

#### Scenario: Every stub form is found
- **WHEN** a stub uses a decorator, `patch.object`, a multi-line `monkeypatch.setattr`, or a dotted target string
- **THEN** the finder reports the enclosing test function
- **Tests:** `tests/test_h2_03_security_stub_guard.py::test_finder_catches_every_stub_form`

### Requirement: Scenarios in started changes name existing tests
`scripts/check_traceability.py` SHALL fail when a `#### Scenario` in an OpenSpec change with one or more ticked tasks has no `- **Tests:**` line, or names a `tests/<file>.py::<test>` ID that does not exist (`ADR-020`).

#### Scenario: Scenario without a Tests line
- **WHEN** a started change has a scenario with no `Tests:` line or a missing test ID
- **THEN** the check reports the spec file and scenario title and fails
- **Tests:** `tests/test_h2_05_traceability.py::test_scenario_check_finds_missing_tests`, `tests/test_h2_05_traceability.py::test_repo_scenarios_name_existing_tests`

### Requirement: ADR claims match Compose and engine config
`scripts/check_traceability.py` SHALL compare each ADR `macy-claims` block with the tier Compose file: `containers` (services without profiles) and `remote_mcp_default`. It SHALL fail on a mismatch, an unknown key or tier, or a `true` default that no engine code reads (`ADR-038`, `ADR-039`).

#### Scenario: Claim does not match Compose
- **WHEN** an ADR claims a container list or `remote-mcp` default that Compose does not give
- **THEN** the check fails and names the ADR and claim
- **Tests:** `tests/test_h2_05_traceability.py::test_claim_check_compares_compose`, `tests/test_h2_05_traceability.py::test_repo_adrs_carry_claims_that_match_compose`

#### Scenario: Default capabilities setting is live
- **WHEN** `MACY_DEFAULT_CAPABILITIES` is set and a workspace has no stored capabilities
- **THEN** the registry uses the setting, and the check fails if no engine code reads it
- **Tests:** `tests/test_h2_05_traceability.py::test_default_capabilities_follow_the_stack_setting`, `tests/test_h2_05_traceability.py::test_claim_check_needs_the_engine_to_read_the_default`

#### Scenario: Check runs on every PR
- **WHEN** `scripts/check.sh` or the CI `check` job runs
- **THEN** it calls `scripts/check_traceability.py`
- **Tests:** `tests/test_h2_05_traceability.py::test_check_runs_in_check_sh_and_ci`

### Requirement: Red-commit evidence is verified before merge
A PR that adds or changes a `test_*.py` file SHALL hold a `test(red):` commit whose added or changed test files fail (pytest exit `1`) at that commit, and CI job `red-evidence` SHALL fail otherwise, unless a commit carries the trailer `Red-Evidence: not-applicable (<reason>)` (`ADR-043`, `F20`).

#### Scenario: Red commit with failing new tests
- **WHEN** the PR holds a `test(red):` commit whose new tests fail at that commit
- **THEN** the `red-evidence` check passes
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_with_failing_new_tests_passes`

#### Scenario: No red commit
- **WHEN** the PR changes test files and holds no `test(red):` commit and no exemption trailer
- **THEN** the `red-evidence` check fails
- **Tests:** `tests/test_h2_06_templates.py::test_missing_red_commit_fails`

#### Scenario: Red commit whose tests pass
- **WHEN** the only `test(red):` commit holds tests that pass at that commit
- **THEN** the `red-evidence` check fails
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_whose_tests_pass_fails`

#### Scenario: No test changes
- **WHEN** the PR changes no test file
- **THEN** the `red-evidence` check passes without a red commit
- **Tests:** `tests/test_h2_06_templates.py::test_pr_without_test_changes_needs_no_red_commit`

### Requirement: Trust-boundary PRs carry a threat model and milestones end with a review
The PR templates SHALL hold a "Threat model / abuse cases" section that asks for `/security-review`, and every milestone exit gate in `H1`, `H2`, and `M15`–`M17` SHALL hold an architecture and security exit review item (`ADR-019`, `F20`).

#### Scenario: Template section present
- **WHEN** a PR template lacks the "Threat model / abuse cases" section or the `/security-review` step
- **THEN** the template test fails
- **Tests:** `tests/test_h2_06_templates.py::test_pr_templates_have_threat_model_section`

#### Scenario: Exit gate without review
- **WHEN** a milestone exit gate lacks the "Architecture + security exit review" item
- **THEN** the exit-review test fails
- **Tests:** `tests/test_h2_06_templates.py::test_every_exit_gate_has_architecture_and_security_review`

### Requirement: Red evidence fails on assertions only
The system SHALL reject a `test(red):` commit whose tests fail on `NotImplementedError`, `ImportError`, `AttributeError`, `NameError`, an undefined table or column, or a missing route name, and SHALL name each such test and its exception type (`ADR-043`). A failed assertion or `pytest.raises` without a raise SHALL count as red evidence.

#### Scenario: Red test fails on a stub
- **WHEN** the tests of a `test(red):` commit fail on `NotImplementedError`, a missing module or a missing attribute
- **THEN** `red_evidence.py` exits non-zero and names the test and the exception type
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_failing_on_a_stub_or_missing_object_fails`

#### Scenario: Red test fails on an assertion
- **WHEN** the tests of a `test(red):` commit fail on `assert` or on `pytest.raises` "DID NOT RAISE"
- **THEN** `red_evidence.py` accepts the commit
- **Slice:** S1
- **Tests:** `tests/test_h2_06_templates.py::test_red_commit_failing_on_an_assertion_passes`

### Requirement: Traceability is checked per ticked slice
The system SHALL check a scenario that has a `- **Slice:** S<n>` line only when slice `S<n>` is ticked in the change's `tasks.md`, and SHALL name that slice in each failure. A scenario without a `Slice` line SHALL be checked once any box of its change is ticked. A `Slice` line that names no slice of `tasks.md` SHALL fail.

#### Scenario: Unbuilt slice names a missing test
- **WHEN** S1 is ticked, S2 is not, and only an S2 scenario names a missing test
- **THEN** `check_traceability.py` passes; when an S1 scenario names a missing test, it fails and names slice S1
- **Slice:** S2
- **Tests:** `tests/test_h2_05_traceability.py::test_scenario_check_skips_scenarios_of_unticked_slices`, `tests/test_h2_05_traceability.py::test_a_slice_listed_twice_counts_as_ticked_when_any_line_is`

#### Scenario: Unknown slice fails
- **WHEN** a scenario has a `- **Slice:** S9` line and `tasks.md` has no S9 box
- **THEN** `check_traceability.py` fails and names the unknown slice S9
- **Slice:** S2
- **Tests:** `tests/test_h2_05_traceability.py::test_scenario_with_an_unknown_slice_fails`
