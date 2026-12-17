# Design — `M16-02` Runs, Site Crawl, and Gate 1 Brief

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-02) · [F18](../../../../docs/features/F18-run-orchestration.md)

```mermaid
flowchart LR
    Runs["Runs screen"] -- "Run now" --> Post["POST /api/v1/runs"] --> RunNow["services.run_now (active campaign)"]
    Runs --> List["GET /api/v1/runs"] --> ListRuns["services.list_runs"]
    Seo["Site & SEO Health: whole site"] --> Crawl["POST /api/v1/audits/crawl"] --> Svc["services.run_site_crawl\nCrawlConfig(plan=free)"]
    Ideas["Content Ideas: approve"] --> Decide["POST /api/v1/ideas/{id}/decide"] --> Brief["services.generate_brief\n(if brand profile exists)"]
```

- Routes add no role checks; `ACTION_ROLES` and `ACTION_CAPABILITY` decide (`H1-02`, `ADR-042`).
- The crawl route always sends `plan="free"`; `CrawlConfig.effective_max_pages` caps a larger request at 20 pages.
- The brief runs after the approval commits, so a brief failure does not undo the approval. Offline brief mode follows the Streamlit rule: `APP_ENV=test` and no LLM integration.
- `ActiveRunExistsError` maps to `409 RUN_ALREADY_ACTIVE`.
