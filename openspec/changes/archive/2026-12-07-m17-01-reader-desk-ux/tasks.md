# Tasks — `M17-01` Reader-first Studio desk

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-07-m17-01-reader-desk-ux` (`admin-ui` delta), open issue #98 under #29.
  - **Verify:** `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — Design tokens from `DESIGN.md`**
  - **Red:** write failing `tests/test_m17_01_design_tokens.py` (token drift, spacing names, bundled fonts, CI lint step).
  - **Green:** `web/DESIGN.md`, `web/src/design-tokens.css`, `web/src/index.css`, `tokens` script, Fontsource deps, CI `web` lint step, `ADR-044`.
  - **Verify:** `uv run pytest tests/test_m17_01_design_tokens.py`; `npx -y -p @google/design.md@0.4.0 designmd lint web/DESIGN.md`.

- [x] **3. Slice 2 — A1 Desk and top navigation**
  - **Red:** write failing Desk, first-run, and budget-meter tests in `web/src/__tests__/UsabilityPolish.test.tsx`.
  - **Green:** `Home.tsx`, `AppShell.tsx`, `components/Cards.tsx`, `lib/status.ts`, `lib/motion.ts`, `App.tsx`.
  - **Verify:** `npm --prefix web test`.

- [x] **4. Slice 3 — A2 Faster Gate 1**
  - **Red:** write failing tests for **Why this score?**, **Approve recommended**, bulk approve, and `J`/`K`/`A`/`S`.
  - **Green:** `ContentIdeas.tsx`, idea mapping in `App.tsx`, locales.
  - **Verify:** `npm --prefix web test`.

- [x] **5. Slice 4 — A3 Reading-first Draft Studio and faster Gate 2**
  - **Red:** write failing tests for Markdown reading, claim markers, unsafe links, **Approve & next**, **Ask AI to fix all**, and the modal dialog.
  - **Green:** `DraftStudio.tsx`, `lib/markdown.tsx`, `App.tsx`.
  - **Verify:** `npm --prefix web test`.

- [x] **6. Slice 5 — A4 SEO, A5 Connect AI, Settings deck**
  - **Red:** write failing tests for fixes-before-meters, 3-step checklist with **Copied**, and one-form-at-a-time tiles.
  - **Green:** `SeoHealth.tsx`, `ConnectAIDrawer.tsx`, `components/SettingsDeck.tsx`, `Settings.tsx`.
  - **Verify:** `npm --prefix web test`.

- [x] **7. Slice 6 — Accessibility gate**
  - **Red:** write failing `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_views_have_no_serious_axe_violations` and `::test_j_studio_reader_desk_journey`; update J-STUDIO for **Edit text** and J-TEAM for the Settings tiles.
  - **Green:** fix every serious or critical axe finding.
  - **Verify:** `npm --prefix web run build`; `uv run pytest tests/e2e/test_marketing_studio_e2e.py` with an isolated database.

- [x] **8. Slice 7 — `v0.6.0` release-check findings (#97)**
  - **Red:** write failing tests for translated quick setups (Wizard, Connected Apps, `tests/test_m17_01_release_findings.py`) and run-list refresh while a run is active.
  - **Green:** `OnboardingWizard.tsx`, `settings/ConnectedApps.tsx`, `Runs.tsx`, `App.tsx`, locales `presetNames.*`.
  - **Verify:** `npm --prefix web test`.

- [ ] **9. Docs & Universal Quality Gate**
  - Update `docs/plans/M17.md`, `docs/plans/README.md`, `docs/README.md`, `docs/guides/user-guide.md`, `docs/features/F19-admin-ui-i18n.md`, `docs/features/F22-pocket-and-modular-capabilities.md`, sidebar mentions in guides, `docs/adr/README.md`.
  - **Verify:** `npm --prefix web run typecheck`; `npm --prefix web test`; `sh scripts/check.sh`; `openspec validate`.
