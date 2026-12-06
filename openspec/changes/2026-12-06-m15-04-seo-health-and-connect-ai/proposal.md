# Proposal

**Plan Item:** `M15-04` — Site & SEO Health, Connect AI drawer, `J-STUDIO`
**Issue:** #27
**Features:** `F08`, `F19`, `F21`, `F22`
**ADRs:** `ADR-036`, `ADR-038`, `ADR-041`

## Why

Studio has nav entries for **Site & SEO Health** and **Connect AI**, but both open the Home screen. Marketers still go to Streamlit to audit a page or to connect Claude, ChatGPT, or an IDE.

## What Changes

- **Site & SEO Health** screen: one URL box calls the existing `POST /api/v1/audits/url`. It shows the `A+..F` grade, the score per category, and **Top 3 fixes** ordered by status (error before warning), category weight, and score.
- **Connect AI** drawer, capability-aware:
  - without `remote-mcp`: the local `stdio` command;
  - with `remote-mcp`: the connector URL for Claude and ChatGPT (OAuth), a personal token generator with an IDE config snippet, and starter prompts.
- New route `GET /api/v1/mcp/connect` returns the public MCP URL (`<origin>/mcp`, `ADR-041` §5), or `null` when the Studio has no public origin.
- `J-STUDIO` Playwright journey (Team editor and Solo Pocket) and an SPA build in the CI `test` job.

## Out of Scope

- Site-wide crawl in Studio (`F08` crawl stays in Streamlit until `M16`).
- Token revoke list in the drawer (Streamlit keeps it until `M16-03`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: SEO Health screen and Connect AI drawer.
