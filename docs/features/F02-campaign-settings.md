# F02 — Campaign settings (locale, volume, schedule, strategy, spend caps)

**Status:** Done · **Milestone:** M1 · **Plan items:** M1-03 · **ADRs:** 004, 015, 016 · **OpenSpec capability:** `campaigns`

## User story
As an owner, I choose the language and market, how many articles per week, when the run happens, the scoring strategy and the spend limits, all without a developer.

## Scope
- In: create and edit a campaign; validation; estimated monthly cost shown before saving.
- Out: several active campaigns per locale (allowed by the schema, but not exposed in the UI yet), scheduled future changes.

## Acceptance criteria
- **AC1** WHEN the owner saves locale `pt-BR`, market `BR`, articles/week 1–20, a valid cron schedule and caps where run ≤ monthly, THEN the campaign is saved and a `settings.changed` event is written with the before and after values.
- **AC2** WHEN the locale is not supported by an active plugin, THEN saving fails and the message names the plugin.
- **AC3** WHEN a spend cap is missing, ≤ 0, or the run cap is greater than the monthly cap, THEN saving fails.
- **AC4** WHEN scoring weights are edited, THEN they must sum to 100; the defaults come from `CampaignConfig`.
- **AC5** WHEN settings change, THEN the next run uses the new values and a run already in progress is unaffected (it uses a snapshot).
- **AC6** WHEN the owner changes the volume, THEN the estimated monthly cost updates before saving.
- **AC7 (`M18-06` S11, #140)** WHEN an admin saves the campaign with `candidate_themes_count` (5–30), `research_depth`, `auto_widen_window`, `image_briefs`, `max_per_source` or `cta_intensity_limits` (only `TOFU`/`MOFU`/`BOFU` set to `low`/`medium`/`high`, else 400), THEN `config` keeps each value; a viewer or editor is refused. `GET /api/v1/campaign/estimate` (`services.estimate_campaign_cost`, any member, `editorial-pipeline`) returns `{"estimate_usd", "basis": "fixed_rates", "cost_tracked"}`: a rough guide from `estimate_monthly_cost` at fixed rates (US$ 6.00 per weekly article and US$ 10.00 research base, scaled by themes and depth), not from `usage_ledger`, with no LLM or network call. `cost_tracked` is true only when the `llm` app runs would use reports the real cost of each call: OpenRouter, including the OpenRouter fallback when no `llm` app is set and an app inherited from a parent workspace (`ADR-046`). Other apps record no cost or a flat `unit_cost_usd`, so the monthly cap may not count the real spend. Stored `cta_intensity_limits` in any case (`tofu: Low`) are normalised on load and save. With `image_briefs` true (the query default) the per-article part is ×1.125, the midpoint of the +10–15 % draft LLM tokens in design §9, applied to the whole per-article part including the research-depth delta. The fake-LLM fixture estimate (characters ÷ 4 over prompt, input and output) is about +17 % for the writer, so the factor will be revised after the first live eval (S7, #136); the form re-estimates when the switch changes. `pillars` and `goal` are stored but nothing reads them yet, so the form does not offer them.

## Data
`campaigns` (locale, market, `articles_per_week`, `schedule_cron`, caps, config, `created_by`)

## Interfaces
- `services.save_campaign()`
- `services.estimate_campaign_cost()` → `GET /api/v1/campaign/estimate`
- `CampaignConfig` contract
- `UnsupportedLocale` raised by plugins

## Tests
| Seam | Test | E2E |
|---|---|---|
| contracts | `CampaignConfig` validation (Hypothesis: weights, caps) | — |
| services | Save, validate, audit event, snapshot semantics | — |
| UI | Set pt-BR, then en-US, volume 1 and caps | **J1** |
| API | `tests/test_m18_06_campaign.py` (estimate route, research keys, viewer refused) | — |

## Dependencies
F01, M0-06 (plugin registry, for the locale check)
