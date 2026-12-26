# Roadmap — Remaining Work After `M15-02` (`H1` + `H2` Hardening → `M15` → `M16` → `M17`)

**Status:** Active (`2026-12-05`) · **Owner:** Product owner · **Branch base:** `dev`

> **Reference:** [Delivery Plan](README.md) · [H1 Plan](H1.md) · [H2 Plan](H2.md) · [M15 Plan](M15.md) · [M16 Plan](M16.md) · [M17 Plan](M17.md) · [ADR-036](../adr/ADR-036-marketing-studio-react-fastapi.md) · [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md) · [ADR-038](../adr/ADR-038-remote-mcp-oauth21-and-user-tokens.md) · [ADR-039](../adr/ADR-039-turnkey-team-deployment.md) · [Security Policy](../../SECURITY.md)

## Quick Summary
- `M13`, `M14`, `M15`, `H1`, and `H2` are complete. `v0.5.0` promotes them to `main`. `M16` is complete (exit review in #28); `v0.6.0` promotes it to `main`. `M17-01`–`M17-03` are merged; `v0.7.0` promotes them to `main`. `M18-01`–`M18-06` are merged; `v0.8.0` promotes them to `main`, with the security fixes of #382. The `M17` exit gate waits for the owner's hallway test and Sentry alert check.
- A post-`M14` architecture review (`2026-12-05`) found defects in access control, remote MCP deployment, and sign-in topology.
- A follow-up analysis found why tests and CI missed them. `H2` closes those verification gaps (#43). `H2-01` and `H2-02` land before `H1-04`.
- Run the **`H1` hardening milestone first**. Then resume `M15-03`.
- Track security defects privately through GitHub Security Advisories (`SECURITY.md`). Public docs describe them at summary level only.

```mermaid
flowchart LR
    Done["M13 + M14 Done\nM15-01, M15-02 Merged"] --> H1A["H1-01, H1-02\nAccess-Control Fixes"]
    H1A --> H1D["H1-03\nADR-040 to ADR-042\n(Identity, Serving, Capabilities)"]
    H1D --> H2A["H2-01, H2-02, H2-06\nTest DB, Stack Smoke, Threat Model"]
    H2A --> H14["H1-04\nRemote MCP Boot"]
    H14 --> H2B["H2-03, H2-04\nStub Guard, Abuse Harness"]
    H2B --> H1B["H1-05, H1-06\nConsent, Sessions"]
    H1B --> H1C["H1-07\nDocs + CI Sync"]
    H1C --> H2C["H2-05, H2-07\nTraceability, Branch Protection"]
    H2C --> M15["M15-03, M15-04\nDraft Studio, SEO Health, J-STUDIO"]
    M15 --> REL["Release v0.5.0\n(dev -> main)"]
    REL --> M16["M16-01 to M16-03\nAdmin Settings, Wizard,\nStreamlit Sunset"]
    M16 --> M17["M17-01 to M17-03\nUX Polish, Railway, Handoff"]
```

---

## 1. Ordered Work Queue

| # | Item | Type | Depends on | Plan | Tracking |
|---|---|---|---|---|---|
| 1 | `H1-01` — Invite redemption authenticates existing accounts *(Done)* | Security fix | — | [H1.md](H1.md#h1-01) | Private advisory + #38 |
| 2 | `H1-02` — Central RBAC action policy and deny-by-default contract test *(Done)* | Security fix | `H1-01` | [H1.md](H1.md#h1-02) | Private advisory + #38 |
| 3 | `H1-03` — ADR-040 unified identity, ADR-041 Studio serving topology, ADR-042 capability enforcement | Decision (docs) | `H1-02` | [H1.md](H1.md#h1-03) | #38 |
| 4 | `H2-01` — Test database isolation and green local suite *(Done)* | Verification | — | [H2.md](H2.md#h2-01) | #43 |
| 5 | `H2-02` — Deployed-shape smoke test in CI (green since `H1-04`) *(Done)* | Verification | `H2-01`, `H1-03` approval | [H2.md](H2.md#h2-02) | #43 |
| 6 | `H2-06` — Threat model, red-commit evidence (ADR-043), milestone exit review *(Done)* | Process | `H2-01` | [H2.md](H2.md#h2-06) | #43 |
| 7 | `H1-04` — Remote MCP boots in Team stack and Pocket `--profile mcp` *(Done)* | Deploy fix | `H1-03`, `H2-02` | [H1.md](H1.md#h1-04) | #38 |
| 8 | `H2-03` — Security-stub guard *(Done)* | Verification | `H2-01` | [H2.md](H2.md#h2-03) | #43 |
| 9 | `H2-04` — Abuse-case contract harness (tenant, identity) *(Done)* | Verification | `H2-03` | [H2.md](H2.md#h2-04) | #43 |
| 10 | `H1-05` — OAuth consent hardening *(Done)* | Security fix | `H1-04`, `H2-04` | [H1.md](H1.md#h1-05) | Private advisory + #38 |
| 11 | `H1-06` — Session and async I/O hardening *(Done)* | Hardening | `H1-03`, `H2-04` | [H1.md](H1.md#h1-06) | #38 |
| 12 | `H1-07` — Docs, ADR status, OpenSpec archive, and web CI sync *(Done; advisories: owner)* | Process | `H1-01` to `H1-06` | [H1.md](H1.md#h1-07) | #38 |
| 13 | `H2-05` — Spec and ADR traceability check *(Done)* | Verification | `H1-07` | [H2.md](H2.md#h2-05) | #43 |
| 14 | `H2-07` — CI required checks and branch protection runbook *(Done; owner applies settings)* | Process | `H2-02` green, `H1-07` | [H2.md](H2.md#h2-07) | #43 |
| 15 | `M15-03` — Draft Studio (Done) | Feature | `H1` and `H2` exit gates | [M15.md](M15.md) | #27 |
| 16 | `M15-04` — Site & SEO Health, Connect AI drawer, `J-STUDIO` *(Done)* | Feature | `M15-03`, ADR-041 | [M15.md](M15.md) | #27 |
| 17 | `M15-05` — Google sign-in in the Studio API (exit-review A1, owner decision 2026-12-06) *(Done)* | Feature | `M15-03`, ADR-040 | [M15.md](M15.md) | #27 |
| 18 | Release `v0.5.0` (`dev` → `main`) *(Done)* | Release | `M15` exit gate | [README.md](README.md) | — |
| 19 | `M16-01` — Admin Settings API, Capability Switchboard, ADR-042 enforcement, workspace switcher *(Done)* | Feature | `M15`, ADR-042 | [M16.md](M16.md) | #28 |
| 20 | `M16-02` — Connected Apps, Webhooks, Onboarding Wizard, Runs, Site Crawl, Join page *(Done)* | Feature | `M16-01` | [M16.md](M16.md) | #28 |
| 21 | `M16-03` — Streamlit sunset (parity gate, Pocket Studio + worker, Studio at `/`) *(Done)* | Feature | `M16-02`, `M15-05` | [M16.md](M16.md) | #28 |
| 22 | Release `v0.6.0` (`dev` → `main`) | Release | `M16` exit gate | [README.md](README.md) | — |
| 23 | `M17-01` to `M17-03` — UX polish, Railway check, handoff (`M17-01` and `M17-02` done; `M17-03` drills done, hallway test pending) | Verification | `v0.6.0` | [M17.md](M17.md) | #29 |
| 24 | Release `v0.7.0` (`dev` → `main`) | Release | `M17-01`–`M17-03` merged | [README.md](README.md) | — |
| 25 | `M18-01` — TinyFish search and fetch connector; `pro_cloud` uses `tinyfish` instead of `brave` | Feature | `v0.7.0` | [change](../../openspec/changes/2026-12-15-m18-01-tinyfish-connector/proposal.md) | #115 |
| 26 | `M18-02` — Editorial reviewer stage and batch sameness check before Gate 2 | Feature | `M18-01` | [change](../../openspec/changes/2026-12-15-m18-02-editorial-reviewer/proposal.md) | #116 |
| 27 | `M18-03` — Studio UX review fixes: one path per screen, unsaved changes, readiness checklist, verified app count, consistency | Feature | `v0.7.0` | [change](../../openspec/changes/archive/2026-12-15-m18-03-studio-ux-review/proposal.md) | #117 |
| 28 | `M18-04` — Studio UX feedback fixes: Connect AI modal, MCP address warning, short menu, language menu, form feedback, switches | Feature | `M18-03` | [change](../../openspec/changes/archive/2026-12-15-m18-04-studio-ux-feedback/proposal.md) | #124 |
| 29 | `M18-05` — Integration inheritance: workspaces use a parent workspace's apps per port (ADR-046) | Feature | `v0.7.0` | [change](../../openspec/changes/archive/2026-12-15-m18-05-integration-inheritance/proposal.md) | #147 |
| 30 | `M18-06` — Draft Studio reading layout and passage anchors, Send to AI (integrated, local, open chat), image briefs, Studio parity with API/MCP/CLI (slices S1–S16) *(Done)* | Feature | `M18-02`, `M18-04`, `M18-05` (S5 `llm_local` builds on inherited apps) | [change](../../openspec/changes/archive/2026-12-15-m18-06-studio-parity-send-to-ai/proposal.md) | #130–#145 |
| 31 | Release `v0.8.0` (`dev` → `main`) | Release | `M18-01`–`M18-06` and #382 merged | [README.md](README.md) | — |

---

## 2. Impact on Planned Milestones

| Milestone | Change caused by `H1` |
|---|---|
| `M15-03` | Build new draft endpoints on the `H1-02` policy table. Do not add ad hoc role checks. |
| `M15-04` | Serve the API per ADR-041 before the `J-STUDIO` Playwright journey. Web CI moves earlier into `H1-07`. |
| `M16-01` | Enforce capabilities in services per ADR-042, not only in navigation. |
| `M16-03` | Remove Streamlit only after Google OIDC works in `engine/api/` (ADR-040, done in `M15-05`) and every page in the [M16 parity table](M16.md#streamlit--studio-parity-recheck-2026-12-06) has a Studio screen. Pocket must run Studio and the embedded worker. |
| `M17-02` | Railway template reuses the `H1-04` `MCP_PUBLIC_URL` derivation and boot smoke test. Decide the Railway topology first: Railway has no Caddy path routing (`ADR-041`). |

---

## 3. Deferred Backlog (Not Scheduled)

| Item | Reason deferred | Revisit when |
|---|---|---|
| Connection pool for `engine.db.get_connection` | Small teams stay under limits | Team stack exceeds ~20 concurrent MCP clients |
| Down-migration for `memberships_role_check` fails when `editor`/`viewer` rows exist | Down-migrations run only in dev | Next role-schema change |
| Rate limit on open RFC 7591 client registration | Low abuse risk on self-hosted installs | First public multi-tenant deployment |
| Shared login rate-limit store across `app` and `studio` (exit-review S3, `ADR-030`) | Counter is in memory per process | Closes in `M16-03` (one sign-in process); revisit for multi-replica deployments |
| Cache Google discovery metadata in Studio sign-in (M15 exit review A5) | One outbound request per sign-in start | Sign-in volume grows |
| Five open Dependabot PRs on `main` (#20–#24) | `sentry-sdk` 3.x and `openai` 3.60 need review | Before release `v0.5.0` |

---

## 4. Exit Criteria for This Roadmap
- [ ] `H1` exit gate in [H1.md](H1.md) and `H2` exit gate in [H2.md](H2.md) are complete on `dev`.
- [ ] `M15` exit gate is complete and `v0.5.0` is released to `main`.
- [ ] `M16` exit gate is complete and Streamlit is removed.
- [ ] `M17` sign-off is recorded.
