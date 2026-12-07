# Proposal

**Plan Item:** `M16-01` — Trusted Sources settings in Studio
**Issue:** #28
**Features:** `F04`, `F19`
**ADRs:** `ADR-014`, `ADR-036`, `ADR-042`

## Why

The `M16` parity table lists Sources as a Studio Settings tab owed by `M16-01`. Only Streamlit can add, edit, or switch off a trusted source today.

## What Changes

- **API:** `GET /api/v1/sources` (read tier); `POST /api/v1/admin/sources` (add or edit) and `PUT /api/v1/admin/sources/{id}/enabled` (admin tier, `editorial-pipeline`). Duplicate domains and bad values return `400`.
- **Sources settings:** a list with an on/off switch per source, and one form to add or edit a source. Studio fills the domain from the address. `pt-BR` and `en-US`.

## Out of Scope

- Sitemap import and source verification (`macy verify-sources`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio Trusted Sources settings.
