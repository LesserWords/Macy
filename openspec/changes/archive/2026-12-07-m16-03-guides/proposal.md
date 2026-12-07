# Proposal

**Plan Item:** `M16-03` — Remove Streamlit (slice 3 of 3: guides)
**Issue:** #28
**Features:** `F19`, `F20`, `F22`
**ADRs:** `ADR-014`, `ADR-036`

## Why

Studio is the only browser surface (#79, #80, #81). The README, user guide, developer guide, credentials guide, runbook, and `F22` still tell readers to use Streamlit, port `8501`, `AUTH_COOKIE_SECRET`, and `/oauth2callback`.

## What Changes

- Rewrite `docs/guides/user-guide.md` for Studio with `docs/templates/guide.md` (~80% ASD-STE100, Mermaid, reference bar, troubleshooting table).
- Update `README.md`, `docs/guides/developer-guide.md`, `docs/guides/environment-and-credentials.md`, `docs/runbook.md`, and `F22` to Studio, `/healthz`, port `8000`, and the Studio Google callback. Developer guide and runbook get the template's Quick Summary and troubleshooting table.
- Mark `ADR-014` `Superseded by ADR-036`. `ADR-036` stays `Proposed` until the product owner accepts it.
- Tick `M16-03` items in `docs/plans/M16.md`.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `operations`: guides describe Studio only and follow the guide template.

## Impact

Docs only.
