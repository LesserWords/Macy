# Proposal

**Plan Item:** none — bug fixes #350, #352 and lines of #353
**Features:** `F19`
**ADRs:** `ADR-013`, `ADR-020`, `ADR-037`, `ADR-044`

## Why

A brief that was written can read as failed, and a second write is a second paid call. Draft Studio offers decisions that the server refuses. Small findings remain from the state and roles change.

## What Changes

- **Write** in the Brief tab keeps its result when a later read fails. A new draft that does not open says that it was written.
- An idea decision that worked says when the lists did not reload.
- Without `team-collab`, Draft Studio disables **Approve**, **Decline** and **Publish** for everyone but the admin who created the campaign, and says why. Home and Draft Studio share the rule.
- The reason of a failed publish goes away once Studio reads a later publication of the same destination.
- **Discard changes** keeps keyboard focus in the decision bar on a draft whose text cannot change.
- The `sources_checked_by_macy` warning has a name in `en-US` and `pt-BR`.
- The traceability check accepts a web test by file and title. Task S4 of `2026-12-23-studio-feedback-roles` is ticked with it.

## Out of Scope

- The `scheduled` branches in the publisher code (#353, another change).
- The text of the warning detail, which the engine writes in English like every other finding.

## Capabilities

### Modified Capabilities
- `admin-ui`: action results, the creator rule in Draft Studio, focus and labels.
- `tooling`: web tests in the traceability check.
