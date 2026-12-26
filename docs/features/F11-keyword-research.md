# F11 — Keyword research

**Status:** Done (M3-01 AC1–AC5 delivered in PR #29) · **Milestone:** M3 · **Plan items:** M3-01 · **ADRs:** 004, 005, 015, 049 · **OpenSpec capability:** `keywords`

> **Reference:** [ADR-049](../adr/ADR-049-keyword-data-source.md) · [ADR-016](../adr/ADR-016-spend-control.md) · [Environment and credentials](../guides/environment-and-credentials.md) · [F09](F09-scoring-and-weekly-report.md) · [F12](F12-editorial-brief.md)

## User story
As an owner, each approved topic comes with search-demand and search-intent data for my market, so articles target terms people actually search for. The zero-key `autocomplete` default gives real phrases with estimated demand (`is_estimate`); measured demand needs `gsc` (impressions for queries your site ranks for) or `dataforseo` (market volume). The `chain` plugin tries them in order and Studio shows the source of each keyword (`ADR-049`).

## Scope
- In:
  - `KeywordProvider` port;
  - `autocomplete` plugin (zero-key default, `ADR-049`);
  - `gsc` plugin for owned sites (impressions of the last 28 days, only with the `route-monitors` capability on, `ADR-049`);
  - `chain` plugin: `gsc`, then `autocomplete`, then `dataforseo`, each step asked only for the terms left without data;
  - `dataforseo` plugin with locale mapping (optional paid top-up when a decision needs market volumes);
  - global `keyword_cache` (fresh for 30 days); `gsc` and `chain` rows use a per-workspace key;
  - `KeywordData.source` per row, shown in the Studio brief panel;
  - cost recorded in `usage_ledger`;
  - `is_estimate` flags.
- Out: rank tracking, competitor SERP analysis.

## Acceptance criteria
- **AC1** WHEN a brief is prepared, THEN keyword data for the topic's seed terms is fetched for the campaign locale and market and stored as a `KeywordData` snapshot on the brief.
- **AC2** WHEN the same (provider, locale, market, normalised keyword) was fetched in the last 30 days, THEN the cache is used and no paid call is made.
- **AC3** WHEN the provider has no data for a term, THEN the brief marks it `is_estimate=true`, and no number is invented.
- **AC4** WHEN a paid call is made, THEN a `usage_ledger` row records its units and cost, and the budget guard is checked before the call.
- **AC5** WHEN the locale isn't supported by the provider, THEN `UnsupportedLocale` is raised (and is already surfaced when the setting is saved, F02).

- **AC6** WHEN `gsc` answers a term, THEN `search_volume` is the sum of impressions of the last 28 days for matching queries, `is_estimate=false`, and `difficulty` and `cpc_usd` stay `0`. Impressions are not search volume.
- **AC7** WHEN the `chain` has no data for a term from a step, THEN the next step gets that term, and the `dataforseo` step runs only with the chain's own credentials, caps and ledger.
- **AC8** WHEN the workspace has the `route-monitors` capability off, or Search Console fails or is not set up, THEN `gsc` has no data and the chain falls through; a failure is never cached.
- **AC9** WHEN a workspace looks up a term, THEN it never receives another workspace's Search Console rows from the cache.

## How a term moves through the chain
```mermaid
flowchart LR
    T["Seed term"] --> G{"gsc: rows for the term?"}
    G -- "yes" --> R["Row: source gsc, impressions"]
    G -- "no data" --> A{"autocomplete: suggestions?"}
    A -- "yes" --> R2["Row: source autocomplete, estimate"]
    A -- "none" --> D{"dataforseo: chain credentials?"}
    D -- "yes" --> R3["Row: source dataforseo, ledgered task"]
    D -- "no" --> R4["Last step's row: estimate, volume 0"]
```

Settings of `chain`:

| Field | Meaning |
|---|---|
| `providers` | Step order. Default `gsc`, `autocomplete`, `dataforseo`. Known `keyword_provider` names only, no repeats, never `chain`. |
| `dataforseo_login`, `dataforseo_password` | Credentials for the `dataforseo` step only. The step is skipped when either is empty. The operator's environment keys are not used. Adding both changes the chain's cache key. |

## Data
`keyword_cache`, `briefs.keywords` (each row has `source`), `usage_ledger`

## Interfaces
- `KeywordProvider.lookup(terms, locale, market)`
- `seo.keywords_for(opportunity)`

## Tests
| Seam | Test | E2E |
|---|---|---|
| plugins | Contract suite, `dataforseo` against recorded HTTP; `gsc` and `chain` against fake Search Console responses (`tests/test_gsc_keywords.py`, `tests/test_keyword_chain.py`) | — |
| core | Cache hit/miss; keyword normalisation (Hypothesis) | — |
| UI / pipeline | Brief shows volumes or an "estimate" label | **J4** (live) |
| UI / offline journey | Brief panel shows the source and an honest label for each keyword | `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_brief_panel` |

## Dependencies
F10, F05, F17
