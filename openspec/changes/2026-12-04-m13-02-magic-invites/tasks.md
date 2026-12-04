# Tasks — `M13-02`

- [x] **1. Archive `M13-01` & Propose `M13-02` OpenSpec**
  - Archive `2026-12-03-m13-01-team-rbac` into active `openspec/specs/`.
  - Propose `2026-12-04-m13-02-magic-invites` and pass `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — `workspace_invites` Migration, Hashing, Redemption & Member Removal Services**
  - **Red:** Write failing tests in `tests/test_m13_02_workspace_invites.py` and `tests/test_tenant_scoping.py` covering SHA-256 token hashing, 7-day expiry, single-use redemption (`accept_workspace_invite` with optional PBKDF2 password), replay/expiry/revocation/email-mismatch rejection, last-admin protection on `remove_workspace_member`, and cross-tenant isolation.
  - **Green:** Add `db/migrations/20261204000001_workspace_invites.sql`, update `db/schema.sql`, and implement invite + member helpers in `engine/db.py` and `engine/services.py`.

- [x] **3. Slice 2 — Capability-Gated `team` UI, `?invite=` Redemption, CLI `macy invite` & Bilingual Catalogs**
  - **Red:** Write failing tests in `tests/test_m13_02_workspace_invites.py` verifying `filter_nav_labels` hides `team` when `team-collab` is disabled and shows `team` when enabled, CLI `macy invite {create,list,revoke}` works cleanly, and `pt-BR`/`en-US` catalogs compile with `0` untranslated/fuzzy strings.
  - **Green:** Update `TeamCollabCapability`, `engine/cli.py`, `app.py`, and `locales/{pt_BR,en_US}/LC_MESSAGES/messages.{po,mo}`.

- [x] **4. Slice 3 — Offline Playwright E2E `J-TEAM`, Docs & Universal Quality Gate**
  - Add `tests/e2e/test_j_team_invites.py` (`J-TEAM`: admin creates invite in UI → editor redeems `?invite=` link → editor approves Gate 1 & Gate 2 → blocked from Integrations).
  - Update `ADR-037`, `F01`, `F19`, `F22`, `docs/guides/user-guide.md`, `docs/guides/developer-guide.md`, and `docs/plans/M13.md` (~80% ASD-STE100).
  - Pass `sh scripts/check.sh` (`100%` diff-cover, `>= 90%` branch coverage, `squawk`, `check-translations`, `check_oss_hygiene.py`, `openspec validate`).
