# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio Runs screen
Studio SHALL let an `admin` or `editor` start a run for the active campaign and SHALL show every member the run history with status, stage, and cost; a `viewer` SHALL NOT start a run (`F18`, `H1-02`).

#### Scenario: Editor starts a run and a viewer cannot
- **WHEN** an editor selects **Run now** and a viewer tries the same
- **THEN** the run shows in the history as queued, a second start returns `409`, and the viewer gets `403`
- **Tests:** `tests/test_m16_02_runs_crawl_gate1.py::test_runs_start_history_and_viewer_refusal`, `web/src/__tests__/RunsAndCrawl.test.tsx`

### Requirement: Studio site crawl mode
Site & SEO Health SHALL offer a whole-site mode that calls `services.run_site_crawl` within the `ADR-028` page caps.

#### Scenario: Crawl request above the cap
- **WHEN** a member asks for a 200-page crawl of a 25-page site
- **THEN** Studio crawls 20 pages, saves the site audit, and shows the grade and the crawl findings
- **Tests:** `tests/test_m16_02_runs_crawl_gate1.py::test_site_crawl_mode_respects_free_plan_cap`, `web/src/__tests__/RunsAndCrawl.test.tsx`

### Requirement: Gate 1 approval creates the brief
Approving an idea in Studio Content Ideas SHALL create its brief when the workspace has a brand profile, as the Streamlit Weekly Report does (`F10`, `F12`).

#### Scenario: Approve an idea with a brand profile
- **WHEN** an admin approves a scored idea in a workspace with a brand profile
- **THEN** the idea is approved and its brief exists
- **Tests:** `tests/test_m16_02_runs_crawl_gate1.py::test_studio_approval_creates_brief`
