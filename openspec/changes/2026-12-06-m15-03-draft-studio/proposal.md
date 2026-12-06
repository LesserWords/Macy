# Proposal

**Plan Item:** `M15-03` — Draft Studio
**Issue:** #27
**Features:** `F13`, `F14`, `F15`, `F16`, `F19`
**ADRs:** `ADR-036`, `ADR-037`

## Why

Marketers review drafts in Streamlit today. The Studio SPA has no draft screen. They cannot fix a sentence, see which sources back each claim, or publish from Studio.

## What Changes

- New service `edit_draft`: an `admin` or `editor` saves title, meta description, or body on the latest revision. The draft goes back to status `draft`, so it must pass a quality check again before Gate 2. The service is in the `H1-02` policy table.
- New `engine/api` routes on `/api/v1/drafts/{id}`: read (Studio view), edit, check again, ask AI to fix, and publish. Each calls one `engine.services` function.
- `web/` gets a **Draft Studio** screen: clean editor (no YAML frontmatter), and an inspector with three tabs: **Fact Check**, **Quality Checklist**, **Publish**. Budget and other errors show as plain-language banners (`pt-BR`, `en-US`).

## Out of Scope

- SEO Health, Connect AI drawer, `J-STUDIO` Playwright journey (`M15-04`).
- Keeping human edits through an **Ask AI to Fix** rewrite. The rewrite starts from the brief; the UI says so.
- Shared login rate-limit store (exit-review S3, `M16`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Draft Studio screen and draft routes.
- `approvals`: a human edit sends the draft back to the quality check before Gate 2.
