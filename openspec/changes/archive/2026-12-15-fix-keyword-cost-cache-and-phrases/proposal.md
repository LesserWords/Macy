# Proposal

**Plan Item:** none — defects found while writing [ADR-049](../../../../docs/adr/ADR-049-keyword-data-source.md) (issue #129)
**Features:** `F09`, `F11`, `F17`
**ADRs:** `ADR-016`, `ADR-031`, `ADR-049`

## Why

Four defects in the keyword path hold for every provider the owner may choose:

1. **DataForSEO cost is under-recorded.** The plugin records `unit_cost_usd` (US$ 0.0005) per keyword. The vendor bills per task of up to 1,000 keywords (US$ 0.09 live). A 5-term brief is logged at US$ 0.0025 and billed at US$ 0.09, so the `ADR-016` caps do not protect the budget.
2. **`deep` pre-score is uncached, unledgered and uncapped.** `_lookup_prescore_keyword_data` calls `lookup` with no connection, so no cache, no ledger row and no cap check apply.
3. **The cache key is wrong.** `brief.py` caches every real provider under `dataforseo`. Autocomplete estimates are served later as DataForSEO data.
4. **Autocomplete drops its phrases.** `lookup` fetches the suggestions and returns only a count-derived volume. The brief LLM never sees the real phrasing. The estimated volume is also not flagged on the trend score.

## What Changes

- `DataForSEOKeywordProvider.Settings.unit_cost_usd` is the price of one task (default US$ 0.09, must be above `0`). `lookup` sends one task per 1,000 terms, checks the run and monthly caps before each task, and records one ledger row per task.
- `deep` pre-score reads `seo.keywords_for`, so the 30-day cache, the ledger and the caps apply. A reached cap leaves the run `blocked` and keeps the partial shortlist.
- `seo.provider_name_for(provider)` names the cache key (plugin name, `fake`, or the lowercased class name). `brief.py` and `score.py` use it. With no provider configured, the brief still reads cached `dataforseo` volumes.
- `KeywordData.related_queries` (default `[]`) holds provider phrases. `autocomplete` fills it. `prompts/brief.md` tells the LLM to prefer them.
- Migration `20261215000003_dataforseo_task_price.sql` moves `keyword_provider` rows of `dataforseo` that still hold the saved old default (`unit_cost_usd` `0.0005`) to `0.09`, and deletes `keyword_cache` rows that autocomplete wrote under `dataforseo` (`is_estimate = true`). Without it, existing workspaces would record US$ 0.0005 per task, about 180 times too low.
- A database error in pre-score is no longer swallowed (the brief already lets `psycopg` errors through).
- **Cache key and phrases (security review of #164):** `keyword_cache` is shared by all workspaces and a workspace admin can set any `base_url`. A custom endpoint now gets its own cache key (plugin name plus a hash of the URL). `autocomplete` keeps at most 10 phrases of at most 100 characters, strips control characters and drops non-text items. A failed lookup's placeholder is not cached.
- DataForSEO records a task that was sent and failed (HTTP error, timeout), refuses a run outside the workspace, and counts the task about to run in the monthly cap.
- A trend score is flagged `is_estimate` when the keyword row is an estimate, not only when the volume is `0`.

## Prompt change (invariant 10)

`prompts/brief.md` gains two clauses about `related_queries`; its SHA-256 `prompt_version` changes. No `-m eval` run: evals call a live LLM (a paid call) and this slice runs offline. The clauses only add an optional input field the LLM may prefer; the owner can run `-m eval` before relying on the new wording.

## Out of Scope

- Changing the provider in use (the owner decides, `ADR-049`).
- A `gsc` keyword adapter.
- Batching pre-score lookups into one DataForSEO task (the cache removes repeat tasks; batching is a later saving).
- Changing the autocomplete volume heuristic.

## Capabilities

### Modified Capabilities
- `spend`: DataForSEO is priced per task and capped before each task.
- `keywords`: cache keyed by the real provider; autocomplete returns phrases.
- `scoring`: deep pre-score uses the cache, ledger and caps; estimated keyword rows flag the trend score.
