# Proposal

**Plan Item:** `M16-01` — Friendly scheduler, strategy presets, Brand Voice chips
**Issue:** #28
**Features:** `F02`, `F03`, `F19`
**ADRs:** `ADR-014`, `ADR-036`, `ADR-037`

## Why

Streamlit asks admins for a cron string, six scoring weights that must sum to 100, and raw lists for the brand rules. `M16-03` removes Streamlit, so Studio needs these settings in plain language first.

## What Changes

- **API:** `GET /api/v1/campaign` and `GET /api/v1/brand`, `GET /api/v1/brand/yaml` (read tier); `PUT /api/v1/admin/campaign`, `PUT /api/v1/admin/brand`, `POST /api/v1/admin/brand/yaml` (admin tier). The services validate cron, weights, and the brand profile; errors return `400`.
- **Campaign settings:** pick weekdays and a time ("Every Monday at 09:00" → `0 9 * * 1`), articles per week, spend caps, and a strategy preset (**Growth / SEO**, **Thought Leadership**, **Product-Led**). Each preset sums to `100`.
- **Brand Voice:** voice and positioning text, banned words as chips, and `.yaml` import and export under **Advanced**.

## Out of Scope

- Sources settings (next PR). Custom per-weight editing (presets only; a stored custom weight set stays as is).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio campaign schedule and strategy presets, and Brand Voice settings.
