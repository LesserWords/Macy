# Proposal

**Plan Item:** `H2-06` — Threat Model, Red-Commit Evidence & Milestone Exit Review
**Issue:** #43
**Features:** `F20`
**ADRs:** `ADR-018`, `ADR-019`, `ADR-043`

## Why

Tests confirm the author's model of the code. The PR template had no step that asks how an attacker misuses a change. Test-first work was claimed with a ticked box, and squash-merge removes the red commit, so nothing checked it. Stacked milestones merged without an architecture or security review between them.

## What Changes

- **Threat model:** The PR template and `docs/templates/pr-plan.md` get a "Threat model / abuse cases" section. It is required for PRs that touch auth, invites, tokens, OAuth, sessions, roles, or capabilities, and it asks for `/security-review`.
- **Red evidence:** `ADR-043` and `scripts/red_evidence.py`. CI job `red-evidence` checks that each PR that changes tests holds a `test(red):` commit whose new tests fail at that commit.
- **Milestone exit review:** `docs/plans/README.md` defines the review. Every exit gate in `H1`, `H2`, and `M15`–`M17` has an "Architecture + security exit review" item.

## Out of Scope

- Making `red-evidence` a required check (`H2-07`).
- Abuse-case test harness (`H2-04`) and security-stub guard (`H2-03`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `tooling`: PR process requires a threat model for trust-boundary changes, verified red-commit evidence, and a milestone exit review.
