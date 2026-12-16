# Architecture Decision Records

One file per decision. Template: [../templates/adr.md](../templates/adr.md). To change a decision, add a new ADR that supersedes the old one; never rewrite history. Every ADR names the plan items (PRs) that implement it.

| ADR | Decision | Status | Features |
|---|---|---|---|
| [001](ADR-001-orchestration.md) | Orchestration: DB state machine + cron; DBOS as the upgrade path | Accepted (M0 spike) | F18 |
| [002](ADR-002-llm-call-pattern.md) | One structured LLM call per step, no agents | Accepted | F09, F12–F14 |
| [003](ADR-003-research-sources.md) | Curated sources first, one search API (Brave); RSSHub/GDELT/Docling trials | Accepted | F07, F08 |
| [004](ADR-004-scoring.md) | LLM scores each criterion, code computes the total | Accepted | F09 |
| [005](ADR-005-ports-and-plugins.md) | Protocol ports + entry-point plugins | Accepted | F05, F07, F11, F16 |
| [006](ADR-006-python-and-quality-gates.md) | Python + fallow-equivalent quality gates | Accepted | all |
| [007](ADR-007-llm-gateway-openrouter.md) | OpenRouter + Instructor | Accepted (M0 spike) | F05, F17 |
| [008](ADR-008-user-configured-integrations.md) | All integrations user-configured; encrypted secrets; `safe_http` | Accepted | F05, F06, F16 |
| [009](ADR-009-multi-workspace-foundations.md) | Multi-workspace foundations from day one | Accepted | F01, F03, F05 |
| [010](ADR-010-data-model-principles.md) | Data model principles | Accepted | all |
| [011](ADR-011-postgres-and-migrations.md) | PostgreSQL 19 (18 until GA) + dbmate + squawk | Accepted | — |
| [012](ADR-012-docker-compose-and-hosting.md) | Docker Compose everywhere; existing VPS + Caddy | Accepted | F20 |
| [013](ADR-013-auth-and-approver.md) | Google OIDC + memberships; approver = campaign creator | Accepted | F01, F10, F15 |
| [014](ADR-014-admin-ui-and-services.md) | Streamlit over services layer; pt-BR/en-US UI | Superseded by ADR-036 | F19 + all screens |
| [015](ADR-015-locale-runtime-setting.md) | Locale and market as runtime settings; pt-BR + en-US first | Accepted | F02 |
| [016](ADR-016-spend-control.md) | User-set spend caps + usage ledger | Accepted | F17 |
| [017](ADR-017-webhooks.md) | Standard Webhooks + transactional outbox | Accepted | F06 |
| [018](ADR-018-testing-strategy.md) | TDD at seams; offline E2E per PR; live E2E nightly | Accepted | all |
| [019](ADR-019-git-ci-pr-workflow.md) | GitHub + Actions; trunk-based small PRs | Accepted | — |
| [020](ADR-020-openspec-workflow.md) | OpenSpec: feature → capability spec, PR → change | Accepted | all |
| [021](ADR-021-publisher-port.md) | CMS-neutral Publisher; `markdown_export` + `http_webhook` | Accepted | F16 |
| [022](ADR-022-source-model.md) | Sources with roles, tiers, fetch modes | Accepted | F04 |
| [023](ADR-023-observability.md) | Usage ledger + Sentry + heartbeat | Accepted | F17, F20 |
| [024](ADR-024-retention-and-privacy.md) | Retention, LGPD, copyright | Accepted | F20 |
| [025](ADR-025-supporting-libraries.md) | lingua-py, Hypothesis (radar Adopt) | Accepted | F14 |
| [026](ADR-026-claim-judge-decision-models.md) | Claim-judge decision models (Jev-only judge accepted) | Accepted | F14 |
| [027](ADR-027-mcp-server.md) | Model Context Protocol server (dual transport, services boundary, fail-closed auth) | Accepted | F01, F20, F21 |
| [028](ADR-028-seo-audit-and-plan-toggles.md) | Modular SEO/GEO audit, bilingual readability & plan-tier toggles | Accepted | F05, F08, F13, F14, F17, F21 |
| [029](ADR-029-capability-plugins-and-switchboard.md) | Two-tier plugin architecture: capability plugins, switchboard & stateless mode | Accepted | F01, F05, F19, F21, F22 |
| [030](ADR-030-pocket-single-container-and-local-auth.md) | Macy Pocket single-container runtime, embedded worker, Python migrations & local auth | Accepted | F01, F18, F20, F22 |
| [031](ADR-031-zero-key-adapters-and-guided-onboarding.md) | Zero-key default adapters (`ollama`, `gnews_rss`, `autocomplete`) & guided URL onboarding | Accepted | F01, F03–F05, F07, F11, F22 |
| [032](ADR-032-oss-context-overlay-and-public-readiness.md) | OSS public-readiness, hybrid 3-layer context overlay + DB snapshot (`MACY_CONTEXT_DIR`), Apache-2.0 & clean `macy` release | Accepted | F01, F03, F04, F08, F09, F20–F23 |
| [033](ADR-033-macy-package-cli-and-tooling-identity.md) | Clean-break unified `macy` Python package, CLI entrypoint, `macy.*` plugin groups & default image identity | Accepted | F01, F05, F18, F20–F23 |
| [034](ADR-034-white-label-brand-composition-and-persona-adaptation.md) | White-label brand composition (YAML `extends`) & pass-by-value cross-workspace persona adaptation | Accepted | F01, F03, F12–F14, F21, F23 |
| [035](ADR-035-configurable-theme-pool-and-research-depth.md) | Configurable theme pool (`5–30`) & two-speed research depth (`shallow \| standard \| deep`) | Accepted | F02, F07–F10, F12, F17, F19, F21 |
| [036](ADR-036-marketing-studio-react-fastapi.md) | Modular Marketing Studio Web UI: `macy[ui]` FastAPI + static React SPA over `engine.services` (capability-gated, zero `[core]`/Pocket bloat) | Accepted | F01–F06, F09, F10, F15, F17, F19, F22 |
| [037](ADR-037-team-rbac-and-magic-invites.md) | Opt-in `team-collab` capability: RBAC (`admin` / `editor` / `viewer`), delegable Gate 1/2 approvals & 7-day Magic Invite Links (off by default in Solo Pocket) | Accepted | F01, F10, F15, F17, F19, F22 |
| [038](ADR-038-remote-mcp-oauth21-and-user-tokens.md) | Modular `remote-mcp` capability: OAuth 2.1 (RFC 9728 + PKCE + DCR) & per-user `user_mcp_tokens` (zero `stdio`/`--stateless` bloat) | Accepted | F01, F19, F21, F22 |
| [039](ADR-039-turnkey-team-deployment.md) | Four-Tier Modular Deployment Matrix (`compose.pocket.yaml` 2-container solo preserved + `compose.team.yaml` + optional `railway.toml`) | Accepted | F20, F21, F22 |
| [040](ADR-040-unified-identity-and-oauth-authorization-server.md) | Unified identity: one sign-in service (Google OIDC + PBKDF2) with revocable sessions in `engine/api/`; OAuth 2.1 authorization server moves to the Studio API, MCP is resource server only | Accepted | F01, F19, F21, F22 |
| [041](ADR-041-studio-serving-topology.md) | Studio serving topology until `M16-03`: separate `studio` (uvicorn) service, Caddy path routing, SPA under `/studio/`; Pocket `--profile mcp` uses personal access tokens only | Accepted | F19, F20, F21, F22 |
| [042](ADR-042-capability-enforcement-in-services.md) | Capability flags are an authorization boundary enforced in `engine.services` next to the `H1-02` role check | Accepted | F01, F19, F21, F22 |
| [043](ADR-043-red-commit-evidence.md) | Red-commit evidence: every PR that changes tests holds a `test(red):` commit whose new tests fail, checked by CI job `red-evidence` | Accepted | F20 |
| [044](ADR-044-open-design-system-design-md.md) | Open design system: `web/DESIGN.md` (Google Labs format) is the single token source, Fontsource fonts are bundled, Studio is reading-first, and the a11y gate is `axe-core` | Accepted | F19, F22 |
| [045](ADR-045-railway-single-caddy-origin.md) | Railway keeps one origin: a public Caddy service routes `/mcp*` to `mcp` and the rest to `studio`; the migration step sets role passwords; backups upload to an S3 bucket | Accepted | F20, F21 |
| [046](ADR-046-integration-inheritance.md) | Workspaces inherit integrations per port from a parent workspace through `workspace_integration_links`; secrets resolve at read time, never copied; `publisher` and `analytics_source` stay per workspace | Accepted | F01, F05, F17, F19 |
| [047](ADR-047-send-to-ai-proposals-and-targets.md) | Send to AI: one server-side prompt assembly, targets `integrated` / `local` (`llm_local`) / open chat, results as proposals a human accepts as an inline edit | Accepted | F13, F15, F19, F21 |
| [048](ADR-048-passage-anchors-and-image-slots.md) | Passage anchors by quote matching (`quote` / `marker` / `document`) and optional `image_slots` in `ContentDraft` | Accepted | F12–F15, F17, F19 |
| [049](ADR-049-keyword-data-source.md) | Keyword data source: `autocomplete` now, a Search Console keyword adapter next, DataForSEO only on demand; fix cache key, ledger pricing, and discarded suggestions | Proposed | F09, F11, F12, F17 |
