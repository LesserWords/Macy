# Delivery Plan: PRs, Checks and Milestone Gates

The MVP is split into **40 core PRs across 6 milestones** (plus `BM-1`–`BM-6` benchmark PRs, `M5-03`–`M5-08` MCP/compliance PRs, `M6-01`–`M6-03` SEO/GEO audit & monitoring PRs, `M7-01`–`M7-04` Pocket & modular capability PRs, `M8-01`–`M8-04` OSS public-readiness & context overlay PRs, `M9-01`–`M9-03` unified `macy` CLI & tooling rename PRs, `M10-01`–`M10-03` multi-mode production hardening PRs, `M11-01`–`M11-03` white-label brand composition & adaptation PRs, `M12-01`–`M12-03` configurable theme pool & research depth PRs, **`M13`–`M16`** marketing team self-service rollout PRs, and **`M17`** post-rollout reading-first UX & Railway deployment verification PRs). Each PR is one vertical slice: it is specified in OpenSpec, built test-first, verified step by step, and merged to a protected `main` (ADR-019).

| Milestone | Weeks | PRs | Plan | Exit gate (all must hold) |
|---|---|---|---|---|
| M0 Foundation | 1–2 | 9 | [M0.md](M0.md) | CI enforces every gate on a skeleton; schema v1 is migrated; a second workspace is isolated; ADR-001 and ADR-007 spikes are decided |
| M1 Research + settings | 3–4 | 12 | [M1.md](M1.md) | Sign-in, settings, brand, sources and integrations screens work in both languages; a 14-day run stores dated, deduplicated records for pt-BR and en-US; offline E2E J0–J3 green; trials decided |
| M2 Scoring + gate 1 + staging | 5–6 | 7 | [M2.md](M2.md) | Report and gate 1 work; signed webhooks are delivered; blog inventory imported; **staging live**; live E2E J0–J4 green 3 nights in a row |
| M3 Keywords + brief | 7 | 3 | [M3.md](M3.md) | Approved topic → brief with keyword data or an estimate label; Docling trial decided |
| M4 Write, evaluate, publish, prod | 8–10 | 7 | [M4.md](M4.md) | Regression cases 1–7 pass; 3 end-to-end articles; publish via both plugins; prod stack and backups; live E2E J0–J8 green 3 nights in a row |
| M5 Production, MCP server & pilot | 11 → +4 wks | 8 (+3 hardening) | [M5.md](M5.md) | PRD §3 success criteria met over 4 weekly runs; MCP server & Agent-Driven Mode compliance pipeline deployed with fail-closed auth, 100% diff-cover, Compose/Caddy smoke & offline/live E2E |
| M6 SEO/GEO Audit, Schema & Monitoring | Post-M5 | 3 | [M6.md](M6.md) | Tiered bilingual readability & 5 JSON-LD schemas; CMS-agnostic URL & bounded site crawler (20/50/200 caps) with optional axe-core/PSI toggles; hybrid GSC, Standard-Webhook monitors & paid RankTrackerPort toggle |
| M7 Pocket & Modular Plugins | Post-M6 | 4 | [M7.md](M7.md) | Path B zero-Docker stateless CLI/MCP (`--stateless`, `uvx macy[core]`); Path A `compose.pocket.yaml` zero-`.env` stack, local PBKDF2 auth, embedded worker, zero-key adapters (`ollama`, `gnews_rss`, `autocomplete`), capability switchboard & 3-step Setup Wizard (`J-POCKET`) |
| M8 OSS Public-Readiness & Context Overlay | Post-M7 | 4 | [M8.md](M8.md) | Hybrid 3-layer context overlay (`MACY_CONTEXT_DIR` → Pocket `/data/context` → OSS) + `workspaces.config.industry_pack_snapshot` DB fallback & UI `.yaml` import/export; neutral `general` + `b2b-saas` starter packs & `seed_example.yaml`; domain-agnostic `prompts/score.md`; Apache-2.0 `LICENSE`/`CONTRIBUTING`/`SECURITY`; sanitized `openspec/changes/archive/`; `check_oss_hygiene.py` & clean `macy` orphan cutover green |
| M9 Unified `macy` CLI & Tooling Rename | Post-M8 | 3 | [M9.md](M9.md) | Clean-break rename of Python package, CLI trigger (`macy`), `macy.*` plugin groups, scheduler crontabs, compliance agent, Compose default `APP_IMAGE=macy`, active OpenSpec specs, and docs with zero legacy `macy` references |
| M10 Multi-Mode Production Hardening | Post-M9 | 3 | [M10.md](M10.md) | Typed `ContentDraft` (`FAQItem`/`DraftCTA`) schema under strict JSON Schema mode, accurate `evaluator_model` provenance, live LLM external draft evaluation, provenance UUID retry validation, autocomplete/research fault isolation, MCP brief `format_slug`/`funnel_stage` overrides, and CLI editorial lifecycle subcommands |
| M11 White-Label Brand Composition & Adaptation | Post-M10 | 3 | [M11.md](M11.md) | Optional `BrandProfile` identity fields (`brand_name`/`target_persona`/`canonical_domain`), acyclic YAML `extends` fixture inheritance, canonical brand prompts, pass-by-value `adapt_brand` rewriter + anti-cannibalization gate + multi-mode CLI/MCP/UI switch (`ADR-034`) |
| M12 Theme Pool (`5–30`) & Research Depth | Post-M11 | 3 | [M12.md](M12.md) | Configurable `candidate_themes_count` (`5..30`) + two-speed `research_depth` (`shallow \| standard \| deep`), round-robin source sampling, `7d→14d→30d` auto-widening, partial-cap shortlist preservation, lazy primary-URL hydration with snippet fallback, per-theme depth override & QOL shortlist UX (`ADR-035`) |
| M13 Modular `team-collab` RBAC, Invites & Team Deploy *(Complete)* | Post-M12 (Phase 1) | 3 | [M13.md](M13.md) | Opt-in `team-collab` capability (`admin`/`editor`/`viewer` + 7-day Magic Invites, off by default in Solo Pocket), `compose.pocket.yaml` 2-container solo preserved, and `infra/compose.team.yaml` auto-HTTPS + backups (`ADR-037`, `ADR-039`) |
| M14 Modular `remote-mcp` (OAuth 2.1 + PATs) *(Complete)* | Post-M13 (Phase 2) | 3 | [M14.md](M14.md) | Opt-in `remote-mcp` capability with `user_mcp_tokens`, OAuth 2.1 + PKCE + RFC 9728/7591, and "Connect Your AI" wizard; `macy[core]` `--stateless` `stdio` untouched (`ADR-038`) |
| H1 Post-M14 Access-Control, Remote MCP & Sign-In Hardening *(In progress)* | Post-M15-02 (blocks M15-03) | 7 | [H1.md](H1.md) | Invite redemption and every role-gated service pass deny-by-default contract tests; ADR-040–042 accepted; Team stack and Pocket `--profile mcp` boot in CI with OAuth discovery smoke; web CI green. Order: [ROADMAP.md](ROADMAP.md) |
| H2 Verification Hardening *(In progress)* | With H1 (blocks M15-03) | 7 | [H2.md](H2.md) | Test DB isolated (`macy_test`) and `check.sh` runs to the end; deployed-shape smoke, security-stub guard, abuse-case harness, and spec/ADR traceability run in CI; threat-model step and milestone exit review in templates; branch protection documented (#43). Order: [ROADMAP.md](ROADMAP.md) |
| M15 Modular `macy[ui]` FastAPI + Studio SPA *(In progress — 2/4, paused for H1)* | Post-M14 (Phase 3) | 4 | [M15.md](M15.md) | `macy[ui]` FastAPI (`engine/api/`) + static React SPA (`0` Node runtime in prod, `0` `[core]` web deps) serving capability-aware Home, Content Ideas, Draft Studio, SEO Health & Connect AI (`ADR-036`) |
| M16 Friendly Admin Settings, Switchboard & Streamlit Sunset *(Planned)* | Post-M15 (Phase 4) | 3 | [M16.md](M16.md) | Friendly Admin Settings, live Capability Switchboard UI, 3-step Guided Wizard, and removal of `app.py`/`streamlit` shrinking Pocket & Team RAM (`ADR-036`) |
| M17 Post-Rollout: Reading-First UX & Optional Railway Check *(In progress — `M17-01` and `M17-02` done; `M17-03` drills recorded, hallway test pending)* | Post-M16 | 3 | [M17.md](M17.md) | 5 screen-by-screen UX passes from the open `web/DESIGN.md` system (`A1`–`A5`, zero serious `axe-core` violations, `ADR-044`), optional `railway.toml` PaaS check (`0` Pocket/`[core]` bloat), and 5-minute non-tech handoff sign-off (`ADR-036`, `ADR-038`, `ADR-039`) |
| BM Claim-judge benchmark | Unscheduled | 6 | [BM.md](BM.md) | Delivered key results D1–D7 met and outcome computed from W1–W9 |

**Scoping documents** (proposals, not scheduled): [SCOPE-shared-settings.md](SCOPE-shared-settings.md) — shared settings across workspaces in Studio; waits for the owner's answers. [SCOPE-content-remix.md](SCOPE-content-remix.md) — one approved article into other content types; waits for the owner's answers. [SCOPE-manual-entry-import.md](SCOPE-manual-entry-import.md) — manual entry and bulk import at any pipeline stage; waits for the owner's answers.

**UX review (2026-12, #279):** [JOURNEYS.md](ux-review-2026-12/JOURNEYS.md) — critical journeys; [REPORT.md](ux-review-2026-12/REPORT.md) — ranked Studio findings with evidence; waits for the owner's ranking.

## Workflow for every PR

1. **Pick** the next PR whose dependencies are merged.
   → verify: the "Depends on" items are merged on `main`.
2. **Branch** as `m<milestone>-<nn>-<slug>`, then `openspec propose`. The change's scenarios are copied from the feature's acceptance criteria (AC).
   → verify: `openspec validate` green; `tasks.md` lists vertical slices, each starting with "write failing test".
3. **Red:** write the failing tests for the first slice.
   → verify: the test run fails for the expected reason (output pasted into the PR).
4. **Green:** write the minimal code to pass, then refactor.
   → verify: tests pass, and `scripts/check.sh` is green.
5. **Repeat** steps 3–4 per slice.
   → verify: every scenario has a `- **Tests:** tests/<file>.py::<test>` line; `scripts/check_traceability.py` (in `check.sh`) fails on a missing or unknown test ID.
6. **E2E:** add or extend the offline journey step if the change is user-facing.
   → verify: `docker compose -f compose.yaml -f compose.e2e.yaml run e2e` is green.
7. **Docs:** update the feature status, the ADR (if a decision changed) and the runbook (if ops changed).
   → verify: the links resolve, and the PR template's docs box is ticked.
8. **Open the PR** with the template ([../templates/pr-plan.md](../templates/pr-plan.md)), the per-step evidence, and required checks green.
   → verify: GitHub shows all required checks passing.
9. **Merge** with a merge commit (`gh pr merge --merge`, ADR-019), then `openspec archive`.
   → verify: the spec is updated; from M2 on, the staging deploy is green.
   → verify: `uv run pytest tests/test_h1_07_docs_and_ci_sync.py -k archived_changes` passes. Archive moves a change one folder deeper: fix relative links (`../../../` becomes `../../../../`).

## Universal checks (required on every PR; enforced by CI where marked)

| Check | Enforced by |
|---|---|
| All §9.4 gates (complexity, dead code, duplication, boundaries, types, tenant scoping, squawk, translations) | CI `check` |
| 100 % diff coverage, ≥ 90 % branch coverage | CI `test` |
| Offline E2E | CI `e2e-offline` |
| `openspec validate` | CI `openspec-validate` |
| `docker compose config` for all files | CI `compose-config` |
| No secrets (gitleaks) | pre-commit + CI |
| Regression evals when `prompts/` or `packs/` changed | CI `eval` (path filter; costs money, capped) |
| Red commit precedes green: new tests fail at the `test(red):` commit (`ADR-043`) | CI `red-evidence` |
| Threat model / abuse cases filled; `/security-review` ran (auth, invites, tokens, OAuth, sessions, roles, capabilities) | Review (template section) |
| Agent-authored PR: `macy-code-reviewer` verdict in the PR body; every `block`/`high` finding fixed or answered | Review (template section) |
| PR ≤ ~400 changed lines (excluding tests and fixtures) | Review |
| Feature, ADR and runbook docs updated (~80% ASD-STE100 + Mermaid diagrams + top `> **Reference:**` links per `docs/templates/guide.md`) | Review (template checkbox) + `check_oss_hygiene.py` |
| Zero bloat on `macy[core]` (`--stateless`) and `compose.pocket.yaml` (Solo Pocket) | CI `test` + `compose-config` |

## Milestone close-out (last day of each milestone)

- [x] Exit gate above demonstrated, with evidence linked in the milestone file (M1–M4 exit gates documented in `docs/plans/M1.md`–`M4.md`; M6–M8 documented in `docs/plans/M6.md`–`M8.md`).
- [x] Every feature touched has its status updated (`F01–F19`, `F21–F23` Done; `F20` M5-01 verified locally/CI, live VPS & M5-02 pilot pending).
- [x] Tech radar reviewed; trial outcomes recorded in TECH-RADAR and the ADRs (DBOS, RSSHub, GDELT, & Docling dropped; `TECH-RADAR.md`, `ADR-001`, `ADR-003`, & `ADR-025` updated).
- [x] Risks in PRD §11 reviewed; new risks added (Paywall/anti-bot scraping mitigation covers gated statistical PDFs).
- [x] Next milestone's PR list re-checked for size; split any PR that exceeds 2 days (`M5-01` 1 day, `M5-02` 4-week pilot).

## Milestone exit review

Do this review before a milestone exit gate is ticked and before the next milestone starts (`H2-06`).

1. **Architecture:** Compare the merged code with the milestone's ADRs. Write each drift as a finding with a fix PR or a new ADR.
2. **Security:** Run `/security-review` on the milestone diff (`git diff <start>..dev`). List the auth, session, token, and capability changes and the abuse-case test for each.
3. **Deployed shape:** Confirm that `stack-smoke` (`H2-02`) is green, or link the PR that makes it green.
4. **Record:** Post the findings as one comment in the milestone issue. Keep security wording at summary level (`SECURITY.md`). Tick the exit-gate item "Architecture + security exit review".

## Critical path

```
M0-01 → M0-03 → M0-04 → M0-05 → M0-06 → M0-07 ─┐
                                               ├→ M1-01 → M1-03 → M1-07 → M1-10 → M2-01 → M2-03 → M3-02 → M4-01 → M4-03 → M4-04 → M4-05 → M5-01
M0-02, M0-08, M0-09 (parallel)                 ┘
Off the critical path: M1-02, M1-04–06, M1-08/09/11/12, M2-02, M2-04–07, M3-01/03, M4-02, M4-06/07

Self-Service Marketing Rollout & Post-Rollout Critical Path:
M13-01 → M13-02 → M13-03 → M14-01 → M14-02 → M14-03 → M15-01 → M15-02 → M15-03 → M15-04 → M16-01 → M16-02 → M16-03 → M17-01 → M17-02 → M17-03
```

Estimates assume about 1 PR per 1–2 days. A slip of more than 2 days on a critical-path PR triggers a re-plan, recorded in the milestone file.
