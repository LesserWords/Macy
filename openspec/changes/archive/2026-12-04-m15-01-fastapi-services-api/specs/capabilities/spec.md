## ADDED Requirements

### Requirement: Zero-bloat macy[ui] packaging and engine.api services boundary
`pyproject.toml` SHALL declare `fastapi` and `uvicorn[standard]` exclusively under `[project.optional-dependencies].ui` (never `[core]`), `engine.cli` and `engine.mcp` (`--stateless`) SHALL import zero modules from `engine.api` or `fastapi`, and `lint-imports` SHALL forbid `engine.api` from importing `engine.db` (`ADR-029`, `ADR-036`).

#### Scenario: Core isolation and import-linter boundary hold
- **WHEN** `pyproject.toml` `[core]` is inspected, `--stateless` CLI/MCP runs, and `lint-imports` checks `engine.api`
- **THEN** `[core]` contains no web server dependencies, `--stateless` imports no `fastapi`/`engine.api` modules, and `lint-imports` reports zero broken contracts
