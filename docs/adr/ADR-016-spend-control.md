# ADR-016: Spend control — user-set caps, enforced from a usage ledger

**Status:** Accepted · **Date:** 2026-11-03 · **Deciders:** Product owner
**Related:** F17, F18, ADR-007 · DATA-MODEL `usage_ledger`

## Context
Costs grow with the articles/week setting and the models the user picks. You decided the limits are set by the user. Paid APIs (DataForSEO, Brave) count toward the limits as well as the LLM.

## Options considered
| Option | Fit |
|---|---|
| **A. Required monthly cap and per-run cap per campaign; every billable call written to `usage_ledger`; guard checked before each call and at stage boundaries** | Hard limit, auditable, per customer |
| B. Rely on provider-side limits only | Coarse, not per campaign, and not visible in the app |

## Decision
A.
- **Settings:** `campaigns.monthly_cap_usd` and `run_cap_usd` are required, with no default; the run cap must be ≤ the monthly cap.
- **Ledger:** LLM cost comes from OpenRouter's `usage.cost`, requested on every call (`usage.include`); every request is charged, including failed parse attempts and the JSON fallback, and the SDK does not retry; 401, 402, 403, 429 and 5xx are not re-sent (other 4xx keep the ADR-007 JSON fallback). A response without `usage.cost` keeps its ledger row (tokens, generation id) at a ceiling estimate (US$ 150 per million tokens, at least US$ 0.01) and fails the call and the run; research and brief evidence steps re-raise it instead of recording a failed item; research also re-raises a reached cap, which leaves the run `blocked` (amended 2026-12-15). A provider that declares `reports_real_cost` goes through this provider-cost path, whatever its class. API cost comes from each plugin's per-unit price (a `Settings` field, so the user can edit it). DataForSEO's price is per task of up to 1,000 keywords (default US$ 0.09, must be above `0`; a migration moves rows saved at the old `0.0005` default); the plugin refuses a run that is not in the workspace, checks the run cap and the monthly cap (counting the task about to run) before each task, and records one row per task sent (at the default endpoint, where the operator's key pays, never below the vendor price of US$0.09, so a workspace setting cannot bypass the caps), also when it fails or times out (a conservative count; a request refused before it left Macy is not recorded), and `deep` pre-score lookups use the same cache, ledger and caps (amended 2026-12-15, `ADR-049`).
- **Other LLM endpoints** (amended 2026-12-15): `openai_compat` and `ollama` record `unit_cost_usd` for each HTTP request, also when the call fails; the client library makes no hidden retries, and a run's caps are checked before each request with `unit_cost_usd` times the attempts of that call so far; without a run, the workspace monthly cap (primary campaign) is checked the same way. Claim-verification escalations go through `structured_call` too and carry the draft; the `verify_claims` summary row counts only the claims Jev or the deterministic check judged, and the Jev call is recorded even when an escalation fails; a Jev reply without `usage.cost` (or without valid JSON) is recorded at the ceiling estimate and stops the call; a `run_id` outside the workspace is refused before any request. A registered `llm` plugin other than `fake` must declare `call_cost_usd()` or `reports_real_cost`, or it is refused as **Unknown cost** (amended 2026-12-15, #152). At price `0`, a call runs only when the host resolves only to loopback addresses, or only to loopback, RFC 1918 or IPv6 ULA addresses (not link-local, metadata or unspecified) and an admin set `free_local` (amended 2026-12-15, #151: a LAN proxy can forward to a paid API). Otherwise it is refused as **Unknown cost** before any request. The HTTP client connects only to an address that this rule accepted, keeps the `Host` header and TLS name, follows no redirects and ignores proxy variables, so DNS rebinding or a redirect cannot move a free call to a paid host. A priced host that resolves to a link-local, metadata, unspecified or multicast address is refused when it connects. The host lookup waits at most 2 s and is cached 30 s (`engine.safe_http.lookup_host`).
- **Per-run cap reached:** the run moves to `blocked(cap_reached)` and can be resumed; a `budget.cap_reached` event is sent. No `run.completed` or `run.failed` event follows, in any stage.
- **Brief at the run cap** (amended 2026-12-15, #152): the run cap stops priced enrichment without failing the brief. Primary-document hydration keeps the fetched text without LLM enrichment, and evidence-fact extraction stops; `evidence_cap_reached` marks either stop. The brief's own LLM call is checked against the cap like any priced call, so a priced endpoint stops the brief there. A missing provider cost and the monthly cap stop the brief at once.
- **Monthly cap reached:** new runs are refused.
- **UI:** shows spend-to-date against both caps, and an estimate for the chosen volume.
- **Staging:** live E2E uses the same mechanism.

## Consequences
- Easier: there are no surprise bills, and cost per article is known.
- Harder: a cap that is set too low blocks runs. The UI shows the estimate before saving.

## Revisit when
Billing is introduced. The ledger is already the metering source.

## Action items
- [x] M0-07: ledger writes from the LLM helper
- [x] M1-10: budget guard + caps UI
- [x] M4-07: cost view per article
- [x] Fix `2026-12-15-fix-llm-cost-and-env-key-scope`: price or refuse non-local LLM endpoints
- [x] Fix `2026-12-15-fix-keyword-cost-cache-and-phrases`: price DataForSEO per task and cap it before each task
