# ADR-036: Modular Marketing Studio Web UI — React SPA + FastAPI (`macy[ui]`) over `engine.services`

**Status:** Accepted (2026-12-08) · **Date:** 2026-12-03 · **Deciders:** Product owner
**Amended by:** [ADR-040](ADR-040-unified-identity-and-oauth-authorization-server.md) (sign-in and sessions) · [ADR-041](ADR-041-studio-serving-topology.md) (serving topology until `M16-03`) · [ADR-044](ADR-044-open-design-system-design-md.md) (design tokens, reading-first layout, motion)
**Related:** features `F01`–`F06`, `F09`, `F10`, `F15`, `F17`, `F19`, `F22`, `ADR-005`, `ADR-014`, `ADR-029`, `ADR-030`, `ADR-037`, `ADR-038` · PRD §6

> **Reference:** [ADR-014](ADR-014-admin-ui-and-services.md) · [ADR-029](ADR-029-capability-plugins-and-switchboard.md) · [ADR-030](ADR-030-pocket-single-container-and-local-auth.md) · [M15 Plan](../plans/M15.md) · [M16 Plan](../plans/M16.md)

## Context
[ADR-014](ADR-014-admin-ui-and-services.md) selected Streamlit for 1–2 internal operators and defined the revisit trigger: replace Streamlit with FastAPI + a frontend over `engine.services` when non-technical users or external teams log in.

Two constraints apply simultaneously:
1. **Non-technical marketing usability:** Marketers need jargon-free cards, inline draft editing, slide-over drawers, and progressive disclosure that Streamlit's full-script rerun model cannot provide cleanly.
2. **Zero bloat for stateless and Pocket users:** `macy[core]` (`--stateless` CLI / `stdio` MCP) must pull zero web dependencies, and `compose.pocket.yaml` (Solo Pocket) must stay a lightweight single-app-container stack with no Node.js runtime or multi-user UI clutter.

## Options considered
| Option | Complexity | Runtime Footprint | Fit |
|---|---|---|---|
| **A. FastAPI (`engine/api/`) + prebuilt static React SPA (`web/dist`, Vite + TypeScript + Tailwind CSS + `lucide-react` icons) packaged solely under `macy[ui]` and capability-gated** (chosen) | Medium | Lighter than Streamlit (~400 KB static bundle, 0 Node runtime, 0 `macy[core]` deps) | Best UX for marketers AND smaller RAM/image footprint for Pocket users |
| B. Restyle Streamlit (`app.py`) | Low | High per-session Python state (~150+ MB deps) | Cannot eliminate full-page reruns or awkward inline editing |
| C. Next.js SSR + FastAPI | High | Requires separate Node.js server in prod | Bloats Solo Pocket and 4 GB VPS memory without adding value |
| D. NiceGUI / Reflex | Medium | Python web runtime | Smaller component ecosystem than `shadcn/ui` |

## Decision
Select **Option A**.

```mermaid
flowchart TD
    Core["macy[core]\nStateless CLI & stdio MCP\n(0 Web Deps)"]
    UI["macy[ui]\nFastAPI (engine/api/) + Static SPA (web/dist)\n(0 Node Runtime in Prod)"]
    Services["engine.services & engine.contracts\n(Single Business Logic Boundary)"]
    Cap{"Enabled Capabilities\n(workspaces.config)"}

    UI --> Services
    Core --> Services
    UI --> Cap
    Cap -- "Solo Pocket Default" --> SoloUI["4 Daily Views + Solo Settings\n(Hides Team Invites & Remote OAuth)"]
    Cap -- "team-collab / remote-mcp On" --> TeamUI["+ Team & Invites + Connect AI OAuth Wizard"]
```

1. **Strict Package Modularity (`pyproject.toml`):**
   - Keep `macy[core]` untouched (zero `fastapi` or `uvicorn` dependencies).
   - Place `fastapi` and `uvicorn` strictly inside `macy[ui]`.
   - Build `web/dist` in a multi-stage `infra/Dockerfile` stage so runtime containers and Python installs never require Node.js.
2. **Strict Services Boundary:** `engine/api/` imports **only** `engine.services` and `engine.contracts`, enforced by `import-linter`.
3. **Capability-Driven Progressive Disclosure (`ADR-029`):**
   - Consolidate 10 technical screens into **4 daily views** (*Home*, *Content Ideas*, *Draft Studio*, *Site & SEO Health*) plus an Admin-only **Workspace Settings** area.
   - Render Team Invite controls and Remote OAuth MCP wizards **only** when the workspace enables `team-collab` or `remote-mcp` capabilities (off by default in Solo Pocket, on by default in Team stack).
4. **Bilingual Parity & Clean Cutover:** Support `pt-BR` and `en-US` via `react-i18next` (CI key-parity check). Keep `app.py` during `M13`–`M15`, then remove `app.py` and `streamlit[auth]` in `M16-03`.

## Consequences
- Easier: Non-technical marketers get a consumer-grade studio; Solo Pocket drops Streamlit's memory overhead while keeping single-container simplicity.
- Harder: Adds a TypeScript/Vite build and test step (`tsc`, `vitest`, Playwright) to CI.

## Revisit when
Macy serves public, unauthenticated SEO-indexed pages from the same web app (requiring SSR).

## Action items
- [x] `M15-01` — Create `engine/api/` under `macy[ui]`, enforce `import-linter`, and verify `macy[core]` zero-web-import isolation
- [x] `M15-02` — Scaffold `web/` (Tailwind CSS; `shadcn/ui` not adopted yet, `pt-BR`/`en-US`), **Home**, **Content Ideas**, and capability-aware navigation
- [x] `M15-03` — Build **Draft Studio** (inline edit, Fact Check sources, Quality Checklist, Publish modal)
- [x] `M15-04` — Build **Site & SEO Health**, **Connect AI** drawer, and Playwright E2E (`J-STUDIO`)
- [x] `M16-01`–`M16-03` — Migrate Admin Settings, add 3-step Guided Onboarding, and remove `app.py` / `streamlit` (#69–#81)
