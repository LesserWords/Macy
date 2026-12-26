# Proposal

**Plan Item:** `H2-03` — Security-Stub Guard
**Issue:** #43
**Features:** `F01`, `F21`
**ADRs:** `ADR-018`

## Why

Twelve test functions in ten files replace auth checks (`require_member`, `_authorize`) with stubs. A stub makes a test pass without the check, so a missing or wrong check can ship with a green suite. Nothing showed which stubs exist or why.

## What Changes

- `tests/security_stubs.py` parses every test module (AST) and finds `patch`, `patch.object`, and `monkeypatch.setattr` calls that target a guarded name.
- `ALLOWLIST` lists today's stubs with a reason each.
- `tests/test_h2_03_security_stub_guard.py` fails on an unlisted stub, a stale entry, or an entry without a reason. It runs in `check.sh` and CI through pytest.
- `docs/guides/developer-guide.md` says when a stub is acceptable.

## Out of Scope

- Removing today's stubs (each one has a reason).
- Abuse-case contract harness (`H2-04`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `tooling`: The test suite fails when a test stubs an auth check without a reasoned allowlist entry.
