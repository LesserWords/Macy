# Proposal

**Plan Item:** none — process issue #244
**Features:** `F20`
**ADRs:** `ADR-043`

## Why

`red_evidence.py` matches only `test_*.py`. A `test(red):` commit that adds Vitest tests under `web/` is never checked, so a web red test can fail on a missing import or pass outright.

## What Changes

- `red_evidence.py` also runs the web test files (`web/src/**/*.test.*`, `web/src/**/*.spec.*`) that each `test(red):` commit adds or changes.
- At that commit it first runs `tsc --noEmit` in `web/`: a TypeScript error is no red evidence.
- Then it runs those files with Vitest: a file that fails to load, a `TypeError`, a `ReferenceError` or a `SyntaxError` is no red evidence. Any other failed test, such as a failed `expect`, counts.
- A PR that changes only web tests now needs a `test(red):` commit too, like `test_*.py` (owner decision).
- It reuses `web/node_modules` of the checkout and runs `npm ci` only when that folder is missing. CI job `red-evidence` gets Node with the npm cache and installs web deps only when the PR touches `web/` or `tests/test_h2_06_templates.py` (owner decision).

## Out of Scope

- e2e (`tests/e2e/`) red checks beyond what pytest already runs.

## Capabilities

### Modified Capabilities
- `tooling`: red evidence covers web tests.
