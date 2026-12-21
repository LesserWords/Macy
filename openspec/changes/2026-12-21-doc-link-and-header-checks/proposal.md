# Proposal

**Plan Item:** none — process issues #242, #243
**Features:** `F20`
**ADRs:** `ADR-020`

## Why

`openspec validate` accepts a `MODIFIED` requirement whose header is missing from the main spec; `openspec archive` then refuses the change at close-out (#218, #239). Archiving also moves files, so relative Markdown links break without a warning.

## What Changes

- `check_traceability.py` fails on a `MODIFIED` requirement header in an open change that the main spec does not have, and names the change and the header (#242).
- `check_traceability.py` fails on a relative link in a tracked `.md` file whose target does not exist, and names the file and the line (#243).
- `scripts/check.sh` and CI job `check` already run `check_traceability.py`; no workflow changes.

## Out of Scope

- `REMOVED` and `RENAMED` headers.
- Anchors (`#section`) inside link targets: the check verifies files only.

## Capabilities

### Modified Capabilities
- `tooling`: two more traceability checks.
