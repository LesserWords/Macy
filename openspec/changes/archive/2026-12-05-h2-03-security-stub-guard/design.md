# Design — `H2-03` Security-Stub Guard

> **Reference:** [H2 plan](../../../../docs/plans/H2.md#h2-03) · [Developer guide](../../../../docs/guides/developer-guide.md) · issue #43

```mermaid
flowchart LR
    Tests["tests/**/*.py"] --> AST["ast.walk: patch / patch.object / setattr calls"]
    AST --> Target{"target leaf in GUARDED?"}
    Target -- "No" --> Ignore["ignore"]
    Target -- "Yes" --> Key["file::test function"]
    Key --> Listed{"in ALLOWLIST with reason?"}
    Listed -- "No" --> Fail["pytest fails"]
    Listed -- "Yes" --> Pass["pass"]
```

- AST, not regex: multi-line `monkeypatch.setattr(` calls and `@patch` decorators are found.
- The key is the enclosing function, so one entry covers several stubs in one test.
- The guard runs as an ordinary pytest test, so `check.sh` and CI run it with no new step.

## Red Evidence (empty `ALLOWLIST`)

```text
FAILED tests/test_h2_03_security_stub_guard.py::test_every_security_stub_is_allowlisted
FAILED tests/test_h2_03_security_stub_guard.py::test_allowlist_entries_are_live_and_reasoned[<empty>]
```
