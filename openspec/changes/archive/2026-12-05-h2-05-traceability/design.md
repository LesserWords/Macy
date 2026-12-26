# Design — `H2-05` Spec & ADR Traceability

> **Reference:** [H2 plan](../../../../docs/plans/H2.md#h2-05) · [ADR-038](../../../../docs/adr/ADR-038-remote-mcp-oauth21-and-user-tokens.md) · [ADR-039](../../../../docs/adr/ADR-039-turnkey-team-deployment.md) · issue #43

```mermaid
flowchart LR
    Changes["openspec/changes/* (ticked task)"] --> Scen["#### Scenario → - **Tests:** IDs"]
    Scen --> Exists{"tests/file.py has def test_x?"}
    ADR["docs/adr/ADR-*.md macy-claims"] --> Claim{"matches compose.<tier>.yaml?"}
    Claim --> Env{"engine reads MACY_DEFAULT_CAPABILITIES?"}
    Exists & Env --> Out["traceability: ok / FAILED"]
```

- A change with no ticked task is only proposed, so the check skips it.
- `containers.<tier>` = Compose services without `profiles`.
- `remote_mcp_default.<tier>` = `remote-mcp` in the `${MACY_DEFAULT_CAPABILITIES:-…}` default, else the manifest default. A `true` claim also needs engine code that reads the variable.

## Finding

The check found that the Team `MACY_DEFAULT_CAPABILITIES` setting was dead config. The registry now uses it as the default for a workspace with no stored capabilities.

## Red Evidence

```text
ModuleNotFoundError until scripts/check_traceability.py stub; then 16 tests fail
(no Tests: lines, no macy-claims blocks, env not read, check not wired)
```
