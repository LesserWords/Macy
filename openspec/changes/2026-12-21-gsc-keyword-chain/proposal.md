# Proposal

**Issue:** #195
**Features:** `F11`
**ADRs:** `ADR-049`, `ADR-016`, `ADR-046`, `ADR-031`

## Why

`ADR-049` picked Search Console as the free demand signal for sites the owner already owns, with autocomplete as the fallback for new topics. Today only `autocomplete` (estimates) and `dataforseo` (paid) exist. A brief cannot show real impressions, and no provider can answer one term from one source and the next term from another.

## What Changes

- **New `gsc` `keyword_provider` plugin** (`engine/integrations/gsc_keywords.py`).
  - It holds no secret. It reads the workspace's own `analytics_source` integration (`gsc`) through `GSCAnalyticsSource.from_workspace_integration`.
  - It reads Search Analytics only while the workspace has the `route-monitors` capability on (`ADR-042`).
  - It asks Search Analytics for exactly the last 28 days (27 days ago through today), `query` contains the term, `country` equals the market.
  - `search_volume` is the sum of impressions of the matching queries. `is_estimate = false`. `difficulty` and `cpc_usd` stay `0`. Impressions are not search volume; the docs and Studio say so.
  - A term with no rows, a workspace without a `gsc` analytics source (or with no credentials, or with `route-monitors` off), an auth error and an error status from Search Console all mean "no data"; only an answer with zero rows is cached.
- **New `chain` `keyword_provider` plugin** (`engine/integrations/keyword_chain.py`). It tries `providers` in order (default `gsc`, `autocomplete`, `dataforseo`). Each step gets only the terms the earlier steps had no data for.
  - The `dataforseo` step uses the chain's own `dataforseo_login` and `dataforseo_password` (secret). It is skipped when either is empty. Its budget checks and `usage_ledger` rows are unchanged (`ADR-016`).
  - A step that raises `ValueError`, `SafeHTTPError`, `OSError` or `GSCAuthError` sends its terms to the next step; budget errors and `UnsupportedLocale` stop the run. While a step is down, rows still open are not cached.
- **`KeywordData.source`** (`"gsc"`, `"autocomplete"`, `"dataforseo"`). It survives the cache and reaches the stored brief keywords, the brief prompt input and the scorer.
- **Per-workspace cache key** for `gsc` and `chain`. `keyword_cache` has no `workspace_id`, so these rows are cached under `<plugin>@<hash of workspace and site>`. Without a workspace they skip the cache.
- **Studio** edits `providers` as a list in Connected Apps, and lists the brief's keywords with source and an honest label for the number.
- `ADR-049` action item, `F11` and the credentials guide point at this change.

Out of scope: Bing, Keyword Planner, Trends (`ADR-049`).
