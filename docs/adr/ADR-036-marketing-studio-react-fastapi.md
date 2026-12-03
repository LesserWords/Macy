# ADR-036: Marketing Studio Web UI — React SPA (Vite + TypeScript + shadcn/ui) + FastAPI over `engine.services`

**Status:** Proposed · **Date:** 2026-12-03 · **Deciders:** Product owner
**Related:** features `F01`–`F06`, `F09`, `F10`, `F15`, `F17`, `F19`, `ADR-014`, `ADR-037`, `ADR-038` · PRD §6

## Context
[ADR-014](ADR-014-admin-ui-and-services.md) chose Streamlit for 1–2 internal technical users and explicitly set the revisit trigger: *"The first external customer logs in, or design matters for sales. Then build FastAPI + a front end over `services`."*

Macy is now being opened to a **non-technical marketing team** operating without daily engineering supervision. The current 93 KB Streamlit app (`app.py`) exposes 10 developer-oriented screens (cron syntax, scoring weights summing to 100, raw YAML fixtures, port plugins, Standard Webhooks, Fernet secrets) and suffers from Streamlit's full-script rerun model, which prevents responsive inline draft editing, slide-over drawers, diff views, and progressive disclosure.

## Options considered
| Option | Complexity | Cost | Fit |
|---|---|---|---|
| **A. FastAPI thin API (`engine/api/`) + compiled React SPA (`web/`: Vite, TypeScript, Tailwind, `shadcn/ui`, `react-i18next`) served from a single container** (chosen) | Medium | \$0 extra infra (fits 4 GB VPS) | Consumer-grade marketing UX; zero Node.js runtime in production; reuses `engine.services` 100% |
| B. Restyle Streamlit with custom CSS/components | Low | \$0 | Cannot remove rerun flicker, clunky form state, or poor inline editing; high UX ceiling |
| C. Next.js SSR + FastAPI | High | Extra container RAM | Unnecessary Node SSR server for an authenticated team app (no public SEO needed on app shell) |
| D. NiceGUI / Reflex | Medium | \$0 | Smaller component ecosystem and lower editorial polish than `shadcn/ui` |

## Decision
Option **A**.
- **Strict Services Boundary:** Create `engine/api/` (FastAPI) importing **only** `engine.services` and `engine.contracts`, enforced by a new `import-linter` contract in `pyproject.toml` (mirroring `engine.cli` and `engine.mcp`).
- **Frontend Stack:** Create `web/` using Vite, React, TypeScript (strict), Tailwind CSS, `shadcn/ui`, and `react-i18next` (`pt-BR` and `en-US` catalogs, CI translation completeness check).
- **Single-Container Serving:** `infra/Dockerfile` builds `web/dist` in a multi-stage Node build step and serves static assets directly from FastAPI (`macy-web`) — no Node.js runtime in production.
- **Progressive Disclosure UX:** Consolidate the 10 technical screens into **4 daily marketing views** (*Home*, *Content Ideas*, *Draft Studio*, *Site & SEO Health*), a **Connect AI (MCP)** drawer, and an Admin-only **Workspace Settings** area.
- **Phased Migration:** Keep `app.py` (Streamlit) available as a fallback during `M13`–`M15`; retire it in `M16` once feature parity and E2E journeys pass.

## Consequences
- Easier: Non-technical marketers get a fast, intuitive, jargon-free editorial studio; REST API contracts are OpenAPI-typed and independently testable.
- Harder: Adds a TypeScript/Vite build + lint/test step (`vitest`, `tsc`, Playwright E2E) to CI and `infra/Dockerfile`.

## Revisit when
Macy requires public SEO-indexed pages served by the same frontend (which would justify SSR), or the frontend team splits into an independent deployment lifecycle.

## Action items
- [ ] `M15-01` — FastAPI shell, session/OIDC auth endpoints, OpenAPI schema & `import-linter` boundary contract
- [ ] `M15-02` — `web/` React + `shadcn/ui` scaffold, bilingual `i18n` (`pt-BR`/`en-US`), Home & Content Ideas views
- [ ] `M15-03` — Draft Studio (inline preview/edit, Fact Check sources, Quality Checklist, Publish modal)
- [ ] `M15-04` — Site & SEO Health view + Connect AI (MCP) drawer + Playwright E2E parity
- [ ] `M16-01` — Admin Workspace Settings (Brand Voice, Sources, Connected Apps, Friendly Scheduler, Team)
- [ ] `M16-03` — Retire legacy `app.py` (Streamlit) and clean up unused UI dependencies
