# Content Intelligence Engine — Documentation

The documents link to each other in a chain: the **PRD** sets what and why; each **feature** spec defines a capability with acceptance criteria; each **ADR** records one decision; each **plan** turns features into PRs with a check for every step; and the **guides** and **runbook** explain how to operate and extend the system.

```
PRD (what/why) ──► Features F01–F23 (acceptance criteria) ──► OpenSpec capability specs (openspec/specs/)
      │                     │                                        │
      └──► ADRs 001–039 ◄───┘  (every decision, linked both ways)     │
                            │                                        ▼
                            └──► Plans M0–M17 ──► each PR = 1 OpenSpec change + step checks + universal checks
```

| Folder / Doc | Contents | Start here |
|---|---|---|
| [PRODUCT-OVERVIEW.md](PRODUCT-OVERVIEW.md) | Product overview, 6-mode comparison matrix, and expected cost per post | [PRODUCT-OVERVIEW.md](PRODUCT-OVERVIEW.md#operating-modes--expected-cost-per-post) |
| [guides/](guides/user-guide.md) | User & Editorial Guide, [Theme Pool & Research Depth Visual Guide](guides/theme-pool-and-research-depth.md), Developer & CLI Guide, Environment Variables & External Credentials, n8n Webhooks & CMS Publishing Guides, [Milestone Delivery Runbook](guides/milestone-delivery-runbook.md) | [user-guide.md](guides/user-guide.md) · [theme-pool-and-research-depth.md](guides/theme-pool-and-research-depth.md) · [environment-and-credentials.md](guides/environment-and-credentials.md) · [milestone-delivery-runbook.md](guides/milestone-delivery-runbook.md) |
| [MCP.md](MCP.md) | MCP server guide (`stdio`, HTTPS `streamable-http` behind Caddy, 17 tools, Agent-Driven Mode compliance loop, URL/site audits) | [MCP.md](MCP.md) |
| [runbook.md](runbook.md) | Staging & prod VPS setup, deploy, rollback, logs, backups, restore, retention purge, LGPD anonymisation | [runbook.md](runbook.md) |
| [prd/](prd/MVP-PRD.md) | MVP PRD: problem, scope, success criteria, architecture, stack, process, risks, decisions log | [MVP-PRD.md](prd/MVP-PRD.md) |
| [features/](features/README.md) | 23 feature specs (user story, scope, acceptance criteria (AC), data, interfaces, tests, dependencies) | [index](features/README.md) |
| [adr/](adr/README.md) | 39 Architecture Decision Records (`001–035` accepted; `036–039` proposed) | [index](adr/README.md) |
| [plans/](plans/README.md) | Delivery plan: PR workflow, universal checks, critical path, milestone files M0–M17 | [overview](plans/README.md) |
| [architecture/](architecture/DATA-MODEL.md) | [DATA-MODEL.md](architecture/DATA-MODEL.md) (full schema), [TECH-RADAR.md](architecture/TECH-RADAR.md), [MVP-Product-Analysis.md](architecture/MVP-Product-Analysis.md) | [DATA-MODEL.md](architecture/DATA-MODEL.md) |
| [../openspec/](../openspec/specs/) | Source-of-truth capability specs and archived PR change deltas | — |
| [templates/](templates/) | [ADR](templates/adr.md), [feature](templates/feature.md), [PR](templates/pr-plan.md), and [~80% ASD-STE100 guide](templates/guide.md) templates | [guide.md](templates/guide.md) |
| [../AGENTS.md](../AGENTS.md) | Agentic engineering, zero-bloat modularity, TDD, and ~80% ASD-STE100 documentation rules | [AGENTS.md](../AGENTS.md) |

## Rules for keeping docs true

1. **New decision** → new ADR from the template, added to [adr/README.md](adr/README.md). Superseding is done with a new ADR, never by editing an accepted one's decision.
2. **New or changed feature** → update its F-file (acceptance criteria and status) and its OpenSpec capability spec in the same PR.
3. **Every PR** names its plan item, features, ADRs and OpenSpec change (PR template).
4. **Milestone end** → close-out checklist in [plans/README.md](plans/README.md): statuses, trial outcomes, risks.
5. **Implementation docs** (`runbook.md`, `guides/`) are updated alongside the behaviour they document.
6. **~80% ASD-STE100 + Visuals** ([templates/guide.md](templates/guide.md), [AGENTS.md](AGENTS.md)): write active voice and imperative steps (`<= 20` words/step, `<= 25` words/sentence), keep code/CLI identifiers in backticks, place a `> **Reference:**` bar at the top, and include Mermaid diagrams for workflows, decisions, and topologies.

## Status (2026-12-06 — `v0.5.0` Released; M13–M15, H1, H2 Complete; M16 Next)

| Area | State |
|---|---|
| PRD | Baseline MVP specification ([MVP-PRD.md](prd/MVP-PRD.md)); pilot criteria §3 evaluated in M5-02 |
| ADRs | 35 accepted (`ADR-001`–`035`) + 4 proposed (`ADR-036`–`039` for self-service marketing rollout & turnkey deployment) |
| Features | `F01–F19`, `F21–F23` Done; `F20` (`M5-01`) verified locally/CI (live VPS awaiting external credentials) |
| Plans | Remaining work order: [ROADMAP.md](plans/ROADMAP.md) (`H1` + `H2` hardening → `M15-03`). **M0–M12** complete (`v0.4.0`); **M13–M14** complete; **M15** complete (`v0.5.0`); `H1-01`–`H1-07` and `H2-01`–`H2-07` merged (branch protection: owner applies the runbook commands); **`M16`** ([M16.md](plans/M16.md)) and **`M17`** ([M17.md](plans/M17.md), post-rollout reading-first UX & Railway deployment check; `M17-01` done, #98; `M17-02` Railway done, #100) in progress; `M5-01a`–`M5-01c` hardening and `M5-02` pilot remaining |
| Remaining before live pilot | Optionally complete `M5-01a`–`M5-01c` hardening PRs, provision production VPS `/opt/macy/prod/.env` & `PROD_*` secrets, push `v0.1.0` (`M5-01`), and run `M5-02` 4-week pilot |
