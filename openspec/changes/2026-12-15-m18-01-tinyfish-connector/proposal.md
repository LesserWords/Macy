# Proposal

**Plan Item:** `M18-01` — TinyFish search and fetch connector
**Issue:** #115
**Features:** `F05`, `F07`, `F22`
**ADRs:** `ADR-003`, `ADR-005`, `ADR-016`, `ADR-031`

## Why

`pro_cloud` binds `news_search` to `brave`. Brave Search API no longer has a free tier, so a new install cannot run `site_search` sources without paying first. The zero-key `gnews_rss` plugin covers news headlines but not search inside a source's site (guides, reports, association pages).

TinyFish offers two REST APIs on one key:
- **TinySearch** (`GET https://api.search.tinyfish.ai`): ranked results with `title`, `snippet`, `url` and optional `date`/`publisher`. It filters by domain (`include_domains`) and date (`after_date`), and sets country and language (`location`, `language`).
- **TinyFetch** (`POST https://api.fetch.tinyfish.ai`): up to 10 URLs per call, returned as main-content markdown with `title`, `author`, `published_date` and `language`.

On the Hobby plan, search and fetch are free within daily allowances. Paid Builder search is `$0.005` per query, the same unit cost Macy records for Brave today.

## What Changes

- **`tinyfish` news search plugin:** `engine/integrations/tinyfish.py` implements `NewsSearchPort`, registered under `macy.news_search`.
  - Locale mapping: `pt-BR`/`BR` → `location=BR`, `language=pt`; `en-US`/`US` → `location=US`, `language=en`. Any other locale raises `UnsupportedLocale`.
  - `domain` → `include_domains`, and `since` → `after_date`.
  - Each request is recorded in `usage_ledger` (`vendor="tinyfish"`, `model="tinysearch"`) at the configured `unit_cost_usd`, default `0`.
- **`tinyfish_fetch` extractor plugin:** implements `ExtractorPort`, registered under `macy.extractor`.
  - Returns a `ResearchRecord` built from TinyFetch markdown.
  - Use it where `trafilatura` gets `bot_blocked` or empty pages. It is not a preset default.
- **Errors:** both plugins map TinyFish errors to clear messages.
  - `401`: missing or invalid key.
  - `402`: no credits.
  - `429` with `details.reason="free_allowance_exhausted"`: daily allowance used. Not retried.
  - `429` otherwise: rate limited. Honour `Retry-After` once.
  - `503`: retried once.
  - Per-URL fetch `errors[]` entries become status records (`raw.fetch_status`), as `trafilatura` returns them.
- **Preset:** `pro_cloud` binds `news_search` to `tinyfish`. `brave` stays registered and selectable in Connected Apps.
- **Docs:** add `TINYFISH_API_KEY` to `docs/guides/environment-and-credentials.md`, and update the `README.md` plugin table, `F07`, `F05` and the `pro_cloud` description strings in `web/src/locales/*.json`.

## Out of Scope

- TinyAgent, TinyBrowser, TinyResearch, TinyMonitor and TinySets (paid per step or run; not needed for search and fetch).
- The `tinyfish` Python SDK. The plugins call REST through `safe_http`, like `brave`, and add no dependency.
- Removing `brave`.
- Changing `pocket_free` or `local_ollama`, which stay zero-key.
- Research-paper search (`domain_type=research_paper`).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `research`: TinySearch `news_search` plugin and TinyFetch extractor plugin.
- `integrations`: `pro_cloud` preset binds `news_search` to `tinyfish`.
