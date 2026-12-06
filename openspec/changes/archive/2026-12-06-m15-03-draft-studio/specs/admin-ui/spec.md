# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Draft Studio screen with inline edit and 3-tab inspector
`web/` SHALL provide a **Draft Studio** screen that edits title, meta description, and body without showing YAML frontmatter, and an inspector with **Fact Check** (source badge per claim), **Quality Checklist** (plain-language items and **Ask AI to Fix**), and **Publish** (confirmation dialog). `engine/api` SHALL serve `GET`/`PATCH /api/v1/drafts/{id}` and `POST /api/v1/drafts/{id}/check`, `/fix`, `/publish`, each calling one `engine.services` function (`ADR-036`).

#### Scenario: Draft routes read, edit, check, fix, and publish through services
- **WHEN** a signed-in `editor` opens, edits, checks, fixes, and publishes a draft through `/api/v1/drafts/{id}`
- **THEN** each route returns the service result, writes need the CSRF header, and the read view holds no YAML frontmatter
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_draft_studio_routes_roundtrip`

#### Scenario: Viewer cannot change a draft
- **WHEN** a `viewer` calls edit, check, fix, or publish
- **THEN** the API returns `403` `PERMISSION_DENIED` and the draft does not change
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_viewer_cannot_change_draft`

#### Scenario: Budget errors show as plain language
- **WHEN** a fix or check stops on a budget cap
- **THEN** the API returns `402` `BUDGET_CAP_EXCEEDED` with a recovery hint and no stack trace
- **Tests:** `tests/test_m15_03_draft_studio_api.py::test_budget_cap_is_plain_language`
