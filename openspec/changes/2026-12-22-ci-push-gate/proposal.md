# Proposal

**Plan Item:** none — process issue #246
**Features:** `F20`
**ADRs:** `ADR-019`, `ADR-043`

## Why

A push to `dev` is nearly always the merge commit of a PR whose head was up to date and green. The push run repeats checks that already passed on that head. In a recent push run `test` took about 7 minutes and `stack-smoke` about 2 minutes. Every other job took under 1 minute.

## What Changes

- New script `scripts/ci_push_gate.py` (stdlib only). It prints `full=false` only when the push is to `dev`, the pushed tree equals the tree of the commit's second parent, and `test` and `stack-smoke` passed there (GitHub Actions check runs). Any doubt prints `full=true`.
- Job `check` runs the script as step `push_gate` and exposes `full` as an output. Jobs `test` and `stack-smoke` run only when `full` is not `false`.
- The gate adds no CI job, so the required checks and branch protection do not change.
- Pushes to `main`, PR runs and the light jobs do not change.
- The workflow gets `checks: read`.

## Out of Scope

- Skipping the light jobs.
- Squash merges: the pushed commit then has no second parent, so the run is full.

## Capabilities

### Modified Capabilities
- `tooling`: a dev push of a green PR tree skips the heavy jobs.
