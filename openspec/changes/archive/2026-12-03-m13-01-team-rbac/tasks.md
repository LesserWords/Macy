# Tasks — `M13-01`

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-03-m13-01-team-rbac` deltas across `access`, `approvals`, and `capabilities`.
  - Verify `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive` exits `0`.

- [x] **2. Slice 1 — Opt-In `team-collab` Capability & Zero-Bloat Defaults**
  - **Red:** Write failing tests in `tests/test_m13_01_team_rbac.py` asserting `discover_capabilities()` includes `team-collab` (`default_enabled=False`), `normalize_enabled_capabilities(None)` omits `team-collab` by default, `bootstrap_onboarding` (`pocket_free` / `local_ollama`) leaves `team-collab` disabled, and `macy[core] --stateless` runs unaffected.
  - **Green:** Add `default_enabled: bool = True` to `CapabilityManifest`, register `TeamCollabCapability` in `engine/capabilities/builtins.py` & `pyproject.toml`, and update `normalize_enabled_capabilities`.

- [x] **3. Slice 2 — `memberships` Role Migration, Normalization & `set_workspace_member_role`**
  - **Red:** Write failing tests in `tests/test_m13_01_team_rbac.py` and `tests/test_tenant_scoping.py` covering `WorkspaceRole` validation, `'owner' -> 'admin'` normalization, DB `memberships_role_check` constraint (`owner`, `admin`, `editor`, `viewer`), `set_workspace_member_role` audit event (`membership.role_updated`), last-admin demotion protection, and cross-workspace isolation.
  - **Green:** Add `db/migrations/20261203000001_team_rbac_roles.sql`, update `db/schema.sql`, and implement `WorkspaceRole`, `normalize_workspace_role`, `require_role`, `upsert_membership`, and `set_workspace_member_role`.

- [x] **4. Slice 3 — Delegable Approvals (`team-collab` On) & `editor`/`viewer` Guardrails**
  - **Red:** Write failing tests in `tests/test_m13_01_team_rbac.py` verifying:
    - With `team-collab` enabled, an `editor` (or co-`admin`) approves/rejects Gate 1 (`decide_topic`, `bulk_reject_topics`), approves/declines Gate 2 (`decide_draft`), and publishes (`publish_draft`, `retry_publication`) on an `admin`-created campaign, stamping `decided_by`.
    - With `team-collab` disabled, non-creator co-owners/editors remain blocked per `ADR-013`.
    - `editor` fails closed (`PermissionError`) on `save_integration`, `apply_integration_preset`, `test_integration`, `save_subscription`, `delete_subscription`, `resend`, `save_campaign` (spend caps/schedule), `save_brand`, `save_source`, `set_enabled_capabilities`, and `set_workspace_member_role`.
    - `viewer` can execute read services and fails closed (`PermissionError`) on all write/run/audit-mutation services.
  - **Green:** Update `_validate_topic_approver` and role checks in `engine/services.py`.

- [x] **5. Docs & Universal Quality Gate**
  - Update `ADR-037`, `F01`, `F10`, `F15`, and `F22` (~80% ASD-STE100 + top `> **Reference:**` links) and tick `M13-01` in `docs/plans/M13.md`.
  - Pass `sh scripts/check.sh` (`ruff`, `mypy`, `complexipy`, `vulture`, `lint-imports`, `jscpd`, `squawk`, `pytest >= 90%` branch, `100%` `diff-cover`, `hotspots.py`, `check_oss_hygiene.py`, `openspec validate`).
