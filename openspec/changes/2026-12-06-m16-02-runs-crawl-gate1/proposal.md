# Proposal

**Plan Item:** `M16-02` — Runs screen, site crawl mode, and Gate 1 brief parity
**Issue:** #28
**Features:** `F10`, `F12`, `F18`, `F19`
**ADRs:** `ADR-028`, `ADR-036`, `ADR-042`

## Why

The `M16` parity table lists three Streamlit screens with no full Studio home: Runs (start a run, run history), the site crawl mode of the SEO & GEO Audit, and brief generation after a Gate 1 approval. `M16-03` removes Streamlit.

## What Changes

- **Runs API:** `GET /api/v1/runs` (read tier) and `POST /api/v1/runs` (write tier, `editorial-pipeline`) start a run for the active campaign. A second active run returns `409`.
- **Crawl API:** `POST /api/v1/audits/crawl` calls `services.run_site_crawl` with the free plan caps of `ADR-028` (20 pages).
- **Gate 1 parity:** approving an idea in Studio creates the brief when the workspace has a brand profile, as the Streamlit Weekly Report does. A brief failure keeps the approval and returns `brief_error`.
- **Studio:** a Runs screen and a whole-site mode in Site & SEO Health. `pt-BR` and `en-US`.

## Out of Scope

- Paid crawl tier: no workspace plan entitlement exists yet.
- Connected Apps, Webhooks, the join page, and the Onboarding Wizard (next `M16-02` PRs).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio Runs, site crawl mode, and Gate 1 brief generation.
