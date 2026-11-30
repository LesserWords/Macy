# Proposal

**Plan Item:** M12 (`M12-01`, `M12-02`, `M12-03` — Configurable Theme Pool & Two-Speed Research Depth)
**Features:** F02, F07, F08, F09, F10, F12, F17, F19, F21
**ADRs:** ADR-002, ADR-003, ADR-004, ADR-014, ADR-016, ADR-027, ADR-029, ADR-035

## Why

Macy currently fixes Gate 1 topic shortlists at `limit=10`, eagerly scrapes full HTML and runs `extract_research` LLM calls on every collected URL before human topic selection, and hardcodes evidence sweep fan-out (`matching_sources[:3]`, `hits[:2]`, `limit=20`) in brief generation. Editorial teams cannot request a broader `15–30` theme pool before choosing topics, cannot opt into cheap headline/snippet screening vs deep research without bloating spend/latency `3×`, and lack Gate 1 ergonomics to scan, filter, bulk-reject, or override research depth per approved theme.

## What Changes

- **Campaign & run theme-pool + depth controls (`M12-01`):** Extend `CampaignConfig` JSONB (`schema_version = 1`, backward compatible) with `candidate_themes_count` (`5..30`, default `10`), `research_depth` (`shallow | standard | deep`, default `"standard"`), `auto_widen_window` (`bool`, default `True`), and optional `max_per_source` (`1..30`, default `None`), plus immutable `ResearchDepthProfile` presets and effective-config snapshots on runs.
- **Two-speed bounded Phase 1 discovery (`M12-01`):** Support `shallow` snippet-only discovery (skipping full scrape/LLM extraction pre-Gate-1), deterministic round-robin per-source sampling, step-wise `7d -> 14d -> 30d` auto-widening when verified items fall short of `candidate_themes_count`, pre-score `already_covered`/rejected filtering, `deep` pre-score SEO volume enrichment, dynamic Gate 1 shortlist size (`5..30`), and partial-shortlist preservation when `budget.check_run_budget` triggers mid-scoring.
- **Phase 2 lazy hydration & depth-parameterized briefing (`M12-02`):** Lazily hydrate `snippet_only` primary documents upon Gate 1 approval with graceful snippet fallback + warning on 404/paywall, parameterize brief evidence collection across `shallow` / `standard` / `deep` (including optional open-web queries and budget-guarded evidence fact extraction), honor per-theme depth overrides without mutating campaign defaults, and update dynamic monthly cost estimation.
- **QOL Admin UI, CLI, MCP, stateless parity & i18n (`M12-03`):** Expose Campaign Settings controls + spend warnings, Gate 1 shortlist progress (`Found X / Target N`), filters (`All | Recommended | Already Covered | Approved | Rejected`), compact cards, per-theme depth override selector, bulk reject, `macy run-week --themes --depth`, `macy brief --depth`, MCP parameters across DB/mock/stateless modes, compiled `pt-BR`/`en-US` translations, and offline E2E coverage.

## Out of Scope

- PostgreSQL DDL schema migrations on `campaigns` or `documents` (JSONB fields retain full `schema_version = 1` compatibility).
- LLM synthesis of ungrounded topics to pad thin RSS feeds (forbidden by `ADR-004`).
- Embedding-based vector semantic deduplication (deferred past M12; existing URL + `pg_trgm >= 0.6` rules remain active).

## Capabilities

### New Capabilities
- None (extends existing campaign, discovery, scoring, briefing, approval, MCP, and CLI capabilities).

### Modified Capabilities
- `campaigns`: Configure `candidate_themes_count` (`5..30`), `research_depth`, `auto_widen_window`, and `max_per_source` with backward-compatible JSONB defaults and dynamic cost estimation.
- `research`: Implement two-speed `shallow` vs `full` discovery, round-robin per-source caps, `7d -> 14d -> 30d` auto-widening, and lazy primary-document hydration with 404/paywall snippet fallback.
- `scoring`: Add pre-score duplicate/`already_covered`/rejected filtering, `deep` SEO volume enrichment, dynamic top-`N` report limits (`5..30`), and partial-shortlist persistence on `CapReachedError`.
- `briefing`: Parameterize evidence sweep depth (`shallow | standard | deep`), support per-theme depth override, budget-guard `deep` evidence extraction, and cap prompt document volume safely.
- `approvals`: Display `Found X / Target N` Gate 1 shortlists up to `30` themes with filter controls, compact layout, per-theme depth override at approval, and bulk reject.
- `mcp-server`: Add `max_themes` / `research_depth` support to `macy_research_topic`, `macy_list_topics_awaiting_approval`, and `macy_get_editorial_brief` across DB, mock, and stateless modes.
- `tooling`: Add `--themes` (`5..30`) and `--depth` CLI flags to `macy run-week` and `--depth` to `macy brief` with parity in `--stateless` mode.

## Key Results: Delivered

| KR | Result | Validation / Evidence |
|---|---|---|
| **D1** | `CampaignConfig` (`5..30`, `shallow\|standard\|deep`) + `ResearchDepthProfile` monotonicity verified cleanly with zero breaking SQL changes | `uv run pytest tests/test_m12_01_theme_pool_discovery.py -k config` exits `0` |
| **D2** | Bounded round-robin `shallow` discovery skips full scraping/LLM extract pre-Gate-1, widens `7d->14d->30d`, filters covered items pre-score, returns up to `30` Gate 1 items, and preserves partial runs on `CapReachedError` | `uv run pytest tests/test_m12_01_theme_pool_discovery.py tests/test_tenant_scoping.py` exits `0` |
| **D3** | Lazy hydration upgrades `snippet_only` docs once on approval (with 404/paywall snippet fallback), `brief` scales evidence sweep by resolved/per-theme depth, and `estimate_monthly_cost()` updates monotonically | `uv run pytest tests/test_m12_02_hydration_and_brief_depth.py` exits `0` |
| **D4** | Admin UI (`pt-BR`/`en-US`), CLI (`--stateless` included), MCP (`DB`/`--mock`/`--stateless`), and offline E2E green across 15–30 theme curation flows | `uv run pytest tests/test_m12_03_surfaces_and_qol.py tests/test_cli.py tests/test_stateless_cli_mcp.py` & `e2e-offline` exit `0` |
| **D5** | Universal CI gates (`check`, `100%` diff-cover, `openspec validate --all --strict`, `check_oss_hygiene.py`, `lint-imports`) pass cleanly | `sh scripts/check.sh` & `openspec validate --all --strict --no-interactive` exit `0` |

## Impact

- **Engine & UI:** `engine/contracts.py`, `engine/research.py`, `engine/strategy/{score,brief}.py`, `engine/pipeline.py`, `engine/services.py`, `engine/db.py`, `engine/cli.py`, `engine/mcp/*.py`, `app.py`, `locales/`.
- **Tests:** `tests/test_m12_01_theme_pool_discovery.py`, `tests/test_m12_02_hydration_and_brief_depth.py`, `tests/test_m12_03_surfaces_and_qol.py`, `tests/test_tenant_scoping.py`, `tests/test_cli.py`, `tests/test_stateless_cli_mcp.py`, `tests/e2e/`.
- **Docs:** `docs/adr/ADR-035-configurable-theme-pool-and-research-depth.md`, `docs/plans/M12.md`, `docs/PRODUCT-OVERVIEW.md`, `docs/MCP.md`, `docs/guides/{user-guide,developer-guide}.md`, `docs/features/F*.md`.
