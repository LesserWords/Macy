# ADR-049: Keyword Data Source — Autocomplete Now, Search Console Next, DataForSEO Only on Demand

**Status:** Accepted (2026-12-16) · **Date:** 2026-12-15 · **Deciders:** Product owner ([#129](https://github.com/LesserWords/Macy/issues/129))
**Related:** features `F09`, `F11`, `F12`, `F17`, `ADR-005`, `ADR-015`, `ADR-016`, `ADR-031`, `ADR-046`

> **Reference:** [F11 — Keyword research](../features/F11-keyword-research.md) · [ADR-031](ADR-031-zero-key-adapters-and-guided-onboarding.md) · [ADR-016](ADR-016-spend-control.md) · [ADR-046](ADR-046-integration-inheritance.md) · [Environment and credentials](../guides/environment-and-credentials.md) · [Issue #129](https://github.com/LesserWords/Macy/issues/129)

> [!NOTE]
> This ADR records the owner's choice (2026-12-16, #129). It does not change code or config. Prices come from the vendor pages on 2026-12-15, checked again on 2026-12-16 (see [Source check](#source-check-2026-12-16)), and can change.

## Context
The `keyword_provider` port is `dataforseo` in the owner's workspaces, with no credentials. Studio shows **Needs key** (#128). The port is optional, so runs still finish. The owner runs 6 brand workspaces (retail: optical, fashion, contact lenses, ERP software, e-commerce, kids) in pt-BR for Brazil. Each brand plans about 4 posts a week, which is about **104 briefs a month**. The LLM budget is a small fixed monthly amount in total.

### What Macy uses keyword data for
| Stage | Code | What happens | Dependency on real volume |
|---|---|---|---|
| Brief | `engine/strategy/brief.py` (`_resolve_brief_keywords`) | Up to 5 seed terms (headline, entities, angle) go to `lookup`. The `KeywordData` rows go **unchanged into the LLM prompt**. | **Soft.** `prompts/brief.md` tells the LLM to anchor `primary_keyword` and 2–5 `secondary_keywords` in the snapshot, and to avoid invented traffic when all rows are `is_estimate`. |
| Score (`deep` depth only) | `engine/strategy/score.py` (`_lookup_prescore_keyword_data`) | One `lookup([seed])` per shortlisted record. | **Flag only.** `search_volume == 0` sets `trend.is_estimate = true`. No number changes a score. |
| Cache | `engine/seo.py` (`keywords_for`), table `keyword_cache` | 30-day cache per provider, locale, market, normalised term. | — |

No code gates a brief on a volume. The pipeline needs two things: **real search phrasing** for the LLM to choose from, and a **coarse demand signal**. Exact monthly volume is a bonus.

### Defects found while reading the code
These apply whichever source the owner picks. All four are fixed by OpenSpec change `2026-12-15-fix-keyword-cost-cache-and-phrases` (amended 2026-12-15). The text below describes the code before that fix.

1. **DataForSEO cost is under-recorded.** The plugin records `unit_cost_usd` (default US$0.0005) per keyword. The vendor bills per task. A brief sends one task of ≤5 terms. Macy records US$0.0025. The vendor bills US$0.09 (live). The ledger is about **36 times too low**, so the ADR-016 caps do not protect the budget.
2. **One task per record in `deep` pre-score.** `_lookup_prescore_keyword_data` makes one call per record. It passes no `conn`, so it has no cache and no ledger row. With DataForSEO, each call is a separate US$0.09 task.
3. **Cache key is wrong.** `brief.py` passes `provider_name="dataforseo"` for every provider except the fake. Autocomplete results are cached under `dataforseo`. After a later switch, a real provider reads those estimates for up to 30 days.
4. **Autocomplete discards its best data.** `AutocompleteKeywordProvider.lookup` fetches the suggestion phrases, then returns only `search_volume = min(10000, count * 150)` and `difficulty = count * 6.5`. The suggestions never reach the brief. Google returns about 10 suggestions at most, so the volume is 0–1,500 and has no link to real demand.

```mermaid
flowchart LR
    Seeds["Up to 5 seed terms per brief"] --> Cache{"keyword_cache hit?"}
    Cache -- "yes" --> Brief
    Cache -- "no" --> Port["KeywordProviderPort.lookup"]
    Port --> AC["autocomplete (free)"]
    Port --> GSC["gsc keyword adapter (free, new)"]
    Port --> DFS["dataforseo (US$0.09 per task)"]
    AC --> Brief["KeywordData rows in the brief prompt"]
    GSC --> Brief
    DFS --> Brief
    Brief --> LLM["LLM picks primary and secondary keywords"]
```

## Options considered
Volume math: 104 briefs a month × 1 task each. "Live" is the only mode the plugin supports.

| Option | Data for pt-BR long-tail retail | Cost per month at this volume | Setup | ToS / stability risk |
|---|---|---|---|---|
| **A. `autocomplete`** (built, ADR-031) | Real phrases people type, in pt-BR. Good for long-tail phrasing in all 3 verticals. No real volume, CPC, or difficulty. | **US$0.** About 520 requests a month. | None. Select the plugin. | Medium. Unofficial endpoint `suggestqueries.google.com`. [Google Terms](https://policies.google.com/terms) bar "automated means to access content". Google has removed an unofficial autocomplete API before. The failure mode is a 429 or a block, and the brief already falls back to estimates. |
| **B. Search Console API** (new adapter; the `analytics_source` plugin `gsc` already holds auth) | Real impressions and clicks for queries the owner's site **already ranks for**. Strong for striking-distance and decay topics. Empty for new topics and new sites. | **US$0.** Quota is 1,200 queries per minute per site ([limits](https://developers.google.com/webmaster-tools/limits)). | Medium. Verify each site. Add a `keyword_provider` adapter that reads cached query rows. | Low. Official API, own data. |
| **C. DataForSEO** (built) | Real Google Ads volume, CPC, competition. Google Ads groups close variants and often returns nothing for rare long-tail terms ([DataForSEO docs](https://docs.dataforseo.com/v3/keywords_data/google_ads/search_volume/live.md)). Weak for narrow ERP and niche optical phrases. | US$0.09 per live task ([pricing](https://dataforseo.com/keyword-planner-api)). **~US$9.36** at 1 task per brief. **~US$2.34** if one task serves a brand-week (26 tasks). `deep` pre-score adds US$0.09 per record. | Low. Owner adds login and password. **US$50 minimum top-up**, credits never expire. | Low. Licensed data. |
| **D. Google Ads Keyword Planner API** | Google's own volume and bid ranges. | Free with an Ads account (per #129; not in Google's docs). | High. A developer token with keyword-research approval is needed. Issue #129 reports weeks of delay, ranges for low-spend accounts, and a Basic-access 404 fixed by enabling keyword research. The cited sources confirm none of the three. | Low. |
| **E. Bing `GetKeywordStats`** | Weekly Bing impressions per term. Bing share in Brazil is small (per #129, unsourced). | Free. | Medium. Only a third-party, unsupported write-up describes it. | Medium. No official contract, so it can change. |
| **F. Google Trends API** | Interest over 5 years, consistently scaled. The page does not state the unit. No volume. | Free. | Alpha. Needs an application ([page](https://developers.google.com/search/apis/trends)). | Medium. Access is limited and prioritised. |

Rejected: scraping Google (ToS), open-source tools (no volume data; per #129, unsourced), SE Ranking (its API add-on starts at US$149/month) and Apify actors (not cheaper than C; per #129, unsourced), SERP APIs (they return result pages, not metrics; per #129, unsourced).

### How the options meet the criteria
| Criterion | A | B | C |
|---|---|---|---|
| Fits the "phrasing + coarse demand" need | Phrasing yes, demand no | Demand yes for owned queries | Both, thin on rare terms |
| Fits the small fixed monthly budget | Yes | Yes | Only with batching. Takes most of the budget at 1 task per brief. |
| Time to value | Today | Days of work per site | One top-up |
| Cold-start (new brand or new topic) | Works | Fails | Works |

## Decision
1. **Now: use `autocomplete` for all six workspaces.** It costs nothing, needs no setup, and covers phrasing for new topics. Set it once on the parent workspace and let children inherit `keyword_provider` (ADR-046).
2. **Fix the four defects first** (see Action items). They are small and they hold for every provider.
3. **Next: add a `gsc` `keyword_provider` adapter** for the sites the owner owns. It returns real impressions as the demand signal. A chain tries `gsc` first and falls back to `autocomplete` for terms the site does not rank for.
4. **Do not fund DataForSEO now.** Keep the plugin. Fund it once (US$50) only when the owner needs market volumes for a specific decision (see Revisit when). Before any top-up, fix the cost ledger and batch the calls.

## Consequences
- Easier: Studio shows a working keyword provider at no cost. The brief LLM sees real pt-BR phrases. The LLM budget stays free of keyword spend.
- Harder: No market-wide volume, CPC, or difficulty. The brief keeps `is_estimate: true` on every row until step 3 lands, and the LLM must not claim traffic numbers.
- Risk: Google can block or remove the autocomplete endpoint. The brief falls back to estimates, so a run does not fail. The owner accepts a Terms-of-Service grey area at about 520 requests a month.
- Risk: GSC data is biased toward topics the site already covers. It finds gaps in what exists, not new markets.

## Revisit when
- Autocomplete returns 429 or empty results on more than 20% of lookups for two weeks.
- The owner wants a volume for an approval decision at Gate 1 that GSC and autocomplete cannot give (for example, a new product category).
- Google Trends API leaves alpha, or Keyword Planner access is approved for the owner's Ads account.

## What changes to adopt it
| Change | Where | Size |
|---|---|---|
| Select `autocomplete` as `keyword_provider` on the parent workspace; link the other five | Studio → Connected Apps, or `macy integrations set --port keyword_provider --plugin autocomplete`, then `macy integrations inherit` | Config only |
| Cache key uses the real plugin name | `engine/strategy/brief.py` lines 841 and 868 (`prov_name`), and `_estimate_keywords_with_cache` | ~10 lines + test |
| Return suggestion phrases in `KeywordData.related_queries` (done; the count-derived volume stays, flagged `is_estimate`) | `engine/integrations/autocomplete_keywords.py` | ~25 lines + test |
| Price DataForSEO per task, not per keyword | `engine/integrations/dataforseo.py` (`unit_cost_usd`, `total_cost`) | ~10 lines + test |
| Cache the `deep` pre-score lookups (done); batching them into one task is a later saving | `engine/strategy/score.py` | ~20 lines + test |
| `gsc` `keyword_provider` adapter (reuses `engine/integrations/gsc.py` auth) | New `engine/integrations/gsc_keywords.py` (`gsc`) and `engine/integrations/keyword_chain.py` (`chain`), both under `macy.keyword_provider` | New plugins, own PR (`2026-12-21-gsc-keyword-chain`) |

## Action items
- [x] Owner accepted this ADR on 2026-12-16 (#129).
- [x] `2026-12-15-fix-keyword-cost-cache-and-phrases` — cache key, autocomplete phrases, DataForSEO per-task price, and pre-score cache, ledger and caps (one PR, red tests first).
- [ ] `2026-12-21-gsc-keyword-chain` — `gsc` keyword adapter and fallback chain. Tick after merge.
- [x] Update [F11](../features/F11-keyword-research.md) and the [credentials guide](../guides/environment-and-credentials.md) after acceptance.

## Source check (2026-12-16)
Each claim in issue #129 that states a fact or a price was read again against its cited source on 2026-12-16. Claims that only name the effort ("new plugin") or repeat a "Free" cell are not listed. **9 confirmed, 5 changed, 10 unsourced** (24 claims). "Unsourced" means the cited sources do not state it. It does not mean the claim is false.

| # | Claim in #129 | Source read | Result |
|---|---|---|---|
| 1 | `autocomplete` is built (ADR-031), free, no key | [ADR-031](ADR-031-zero-key-adapters-and-guided-onboarding.md), `engine/integrations/autocomplete_keywords.py` | Confirmed |
| 2 | Autocomplete volume is `count * 150`, capped at 10,000 | `autocomplete_keywords.py` line 141 | Confirmed |
| 3 | Search Console: free, real impressions and clicks, only for queries the site ranks for | None cited in #129 | Unsourced (the quota page confirms the 1,200 queries per minute per site only) |
| 4 | Search Console needs a new plugin (OAuth) | `engine/integrations/gsc.py` | Changed. The `analytics_source` plugin `gsc` already holds service-account and OAuth auth. Only a `keyword_provider` adapter is new. |
| 5 | Bing `GetKeywordStats`: weekly broad and strict impressions per keyword, country and language | Analytics Edge page | Confirmed |
| 6 | Bing data is market-wide, not site-specific | Analytics Edge page | Confirmed. The parameters are query, country and language; there is no site parameter. |
| 7 | Bing: undocumented, could change | Analytics Edge page | Unsourced. The page is an unsupported third-party side project. It calls the tool hidden in the Webmaster Tools UI. It does not say the API can change. |
| 8 | Bing share in Brazil is small | None | Unsourced |
| 9 | Keyword Planner returns average monthly searches, competition, bid ranges | Google Ads historical-metrics page | Confirmed. It also returns up to 4 years of monthly volumes and up to 10,000 keywords per request. |
| 10 | Keyword Planner is free with an Ads account, no spend needed | Google Ads historical-metrics page | Unsourced |
| 11 | Developer-token approval takes weeks | None | Unsourced |
| 12 | Basic-access tokens got 404 until "Researching keywords" was enabled | Google Ads API forum thread (June 2025) | Changed. The thread shows a Basic-access token with 404 on `KeywordPlanIdeaService`. The poster asked whether that use was enabled. The only reply suggested a newer API version. The thread shows no fix. |
| 13 | Without spend, Google may return ranges | Google Ads historical-metrics page | Unsourced |
| 14 | Trends API is a limited alpha that needs an application | Google Trends API page | Confirmed |
| 15 | Trends: rolling 5 years, consistently scaled | Google Trends API page | Confirmed |
| 16 | Trends: relative interest, not volumes | Google Trends API page | Unsourced. The page says the data is not scaled 0–100. It does not say what the unit is. |
| 17 | DataForSEO: US$50 minimum top-up | DataForSEO keyword-planner and pricing pages | Confirmed. Credits do not expire. |
| 18 | DataForSEO: about US$0.06 per task of up to 1,000 keywords (standard queue) | DataForSEO keyword-planner page | Confirmed. Live mode is US$0.09 per task. |
| 19 | DataForSEO gives real Google Ads volume, CPC, difficulty | DataForSEO keyword-planner page | Changed. The page lists volume, CPC, competition, top-of-page bids and 12 months of history. It does not mention difficulty. |
| 20 | SE Ranking API from US$50 | SE Ranking article | Changed. The table says US$50/mo and the text a US$50 minimum deposit. The API add-on starts at US$149/month, standalone at US$179/month. The article is by a competitor of DataForSEO. |
| 21 | Apify keyword actors are not cheaper than DataForSEO | SE Ranking article | Unsourced. Apify is not on the page. |
| 22 | Open-source tools have no volume data without scraping | None | Unsourced |
| 23 | SERP APIs return result pages, not keyword metrics | None | Unsourced |
| 24 | Recommendation: a US$50 top-up at about US$0.06 per 1,000 keywords lasts long | `engine/integrations/dataforseo.py` | Changed. The plugin calls the live endpoint at US$0.09 per task (`DEFAULT_TASK_PRICE`). |

None of the changes alter the decision. Claims 4 and 24 were already in this ADR. Claims 10–13 make option D less certain, not more attractive.

## Sources
All links read again on 2026-12-16.

- DataForSEO prices and minimum top-up: [keyword-planner-api](https://dataforseo.com/keyword-planner-api), [pricing](https://dataforseo.com/pricing) (read 2026-12-15). Issue #129 quotes US$0.06 per task; that is the standard queue. The plugin calls the live endpoint at US$0.09.
- Google Ads historical metrics: [docs](https://developers.google.com/google-ads/api/docs/keyword-planning/generate-historical-metrics).
- Google Ads API forum, Basic-access 404: [thread](https://groups.google.com/g/adwords-api/c/EvQHQKHcoPY/m/Rm0BYsHzCAAJ).
- Bing `GetKeywordStats` (third-party): [Analytics Edge](https://bing-webmaster-api.analyticsedge.com/getkeywordstats/).
- DataForSEO alternatives (by a competitor): [SE Ranking](https://seranking.com/blog/dataforseo-alternatives/).
- Google Trends API alpha: [docs](https://developers.google.com/search/apis/trends).
- Search Console quotas: [limits](https://developers.google.com/webmaster-tools/limits).
- Google Terms, "Don't abuse our services": [terms](https://policies.google.com/terms).
- Autocomplete is undocumented and has been withdrawn before: [Growth Rocks](https://growthrocks.com/glossary/googles-query-suggest-api/), [Wordtracker](https://app.wordtracker.com/blog/keyword-research/changes-to-googles-autocomplete-api-and-the-effect-on-keyword-research).
