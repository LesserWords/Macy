# Design — `M18-01` TinyFish connector

## Context

`BraveNewsSearch` (`engine/integrations/brave.py`) is the only keyed `news_search` plugin. Research calls it for topic queries and for `fetch_mode: site_search` sources (`build_site_search_query` adds `site:<domain>`). Facts below come from TinyFish docs read on 2026-12-15: `docs.tinyfish.ai/tinysearch/api/search.md`, `tinyfetch/api/fetch.md`, `error-codes.md`, `authentication.md` and `tinyfish.ai/pricing`.

## Decisions

1. **REST through `safe_http`, no SDK.** Same pattern as `brave`, keeping URL validation (`validate_safe_url`) and adding no dependency.
2. **Auth:** header `X-API-Key`. `Settings.api_key: SecretStr`, default from `TINYFISH_API_KEY`. Connected Apps renders it as a password input (existing `Settings` JSON Schema path).
3. **Search request mapping:**

   | Port argument | TinySearch parameter |
   |---|---|
   | `query` | `query` (≤ 2000 chars, truncated) |
   | `domain` | `include_domains=<domain>` (not `site:`, as the docs recommend) |
   | `since` | `after_date=YYYY-MM-DD` |
   | `locale`/`market` | `location`/`language` (`BR`/`pt`, `US`/`en`) |
   | — | `domain_type`: `news` for topic queries (no `domain`), `web` for site search |
   | — | `page`: `0`..`Settings.max_pages - 1`, default 1 page; there is no documented count parameter |

4. **Response mapping to `ResearchRecord`:**
   - `title` → `headline`.
   - `snippet` → `summary`.
   - `url` → `url` and `canonical_url` (via `canonicalize_url`).
   - `date` → `published_at`, through `resolve_date_status`.
   - `publisher`, else `site_name`, else hostname → `source`.
   - `source_type="news"` (as `brave`).
   - Records older than `since` are dropped.
5. **Fetch extractor:**
   - Request: `POST {"urls": [url], "format": "markdown", "ttl": <Settings.ttl_seconds>}`. The client timeout is ≥ 150 s, per TinyFish's guidance (110 s per URL, 120 s CDN limit).
   - Mapping: `text` → body; `title`, `author` and `published_date` → record fields; `final_url` → canonical URL.
   - An entry in `errors[]` becomes a status record with `raw.fetch_status` set to the code (`bot_blocked`, `login_required`, `page_not_found`, …), matching `trafilatura`. Account errors (`401`, `402`, exhausted allowance) raise `TinyFishError`.
   - Given `html` is parsed locally with `trafilatura` at no cost. Without `html`, `robots.txt` is checked first (`respect_robots_txt`, default on), reusing `trafilatura`'s `check_robots_allowed`.
6. **Spend (`ADR-016`):**
   - Every search request records one unit; every fetch records one unit per URL.
   - `unit_cost_usd` defaults to `0` (Hobby). The owner sets `0.005` when on the Builder plan.
   - The daily free allowance surfaces as a clear error, not a silent empty result.
7. **Rate limits:**
   - Read `X-RateLimit-Remaining` and `Retry-After`.
   - Retry once on `429` (except `free_allowance_exhausted`) and on `503`, then fail the stage with the error code.
   - `X-Request-ID` is logged and never the key.

## Risks

- **Free limits are inconsistent in the docs.** The pricing page shows 30/min and 500/hour for search; the reference shows 12,000/day; fetch is 1,000 URLs/day. Treat limits as runtime facts from headers, not constants, and document both in the credentials guide until TinyFish confirms.
- **Terms not documented:** robots.txt handling, data retention and attribution are not in the API docs. The owner must confirm them in TinyFish's terms before enabling `tinyfish` for production workspaces. Macy's own crawler still respects robots.txt; this plugin does not change that.
- **Result count unknown:** per-page count is undocumented. `max_pages` bounds spend; contract tests use recorded responses.

## Test Plan

- Recorded-HTTP contract suite for `tinyfish`: the `NewsSearchPort` contract, plus locale mapping, `include_domains`, `after_date`, ledger row and the error mapping (`401`, `402`, `429` free allowance, `429` retry, `503` retry).
- Recorded-HTTP contract suite for `tinyfish_fetch`: the `ExtractorPort` contract, plus `errors[]` mapping and date resolution.
- Preset test: `pro_cloud` binds `tinyfish`.
- One opt-in live smoke (`pytest -m eval`, needs `TINYFISH_API_KEY`): one `pt-BR` site search on `sebrae.com.br`, and one fetch.
