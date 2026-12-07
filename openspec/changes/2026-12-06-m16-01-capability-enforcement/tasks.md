# Tasks — `M16-01` Capability Enforcement

## Vertical Slices (`Red → Green → Refactor`)

- [x] **1. OpenSpec Proposal & Validation**
  - Propose `2026-12-06-m16-01-capability-enforcement` (`capabilities` delta) and run `openspec validate --all --strict --no-interactive`.

- [x] **2. Slice 1 — One map from manifests**
  - **Red:** `tests/test_m16_01_capability_enforcement.py` requires one `ACTION_CAPABILITY` entry per manifest-owned service.
  - **Green:** Add `CapabilityManifest.services`, `ACTION_CAPABILITY`, and `CapabilityDisabled`.

- [x] **3. Slice 2 — Deny when off**
  - **Red:** An admin calls every owned service in a core-only workspace and gets `CapabilityDisabled` before any other outcome.
  - **Green:** `_authorize` checks the capability after the role.

- [x] **4. Slice 3 — Surfaces**
  - **Red:** The Studio API returns `403 CAPABILITY_DISABLED`; MCP returns `CAPABILITY_DISABLED`.
  - **Green:** Map `CapabilityDisabled` in `engine/api/errors.py` and `engine/mcp/errors.py`; the SPA skips Content Ideas when `editorial-pipeline` is off.

- [x] **5. Docs & Universal Quality Gate**
  - Update `ADR-042`, `F22`, `docs/MCP.md`, and tick the item in `docs/plans/M16.md`.
  - Pass `sh scripts/check.sh`.
