# Proposal

**Plan Item:** `M16-01` — Capability enforcement in services (first slice)
**Issue:** #28
**Features:** `F01`, `F21`, `F22`
**ADRs:** `ADR-042`, `ADR-029`, `ADR-037`

## Why

A workspace admin can switch a capability off. Only MCP tool calls check that switch. The Studio API, the CLI, and Streamlit still run the services of a capability that is off, so "off" does not mean off. Each new surface must copy the MCP check.

## What Changes

- **Manifests own services:** `CapabilityManifest` gets a `services` field. Each optional capability lists the services it owns.
- **One map:** `engine.services.ACTION_CAPABILITY` maps each owned service to its capability. The map comes from the manifests.
- **One check:** `_authorize` checks the role, then the capability. A capability that is off raises `CapabilityDisabled` (a `PermissionError`).
- **Error mapping:** The Studio API returns `403` with code `CAPABILITY_DISABLED`. MCP returns `CAPABILITY_DISABLED`.
- **Studio:** The SPA reads Content Ideas only when `editorial-pipeline` is on.
- **Contract test:** Every owned service has one map entry and is denied to an admin when its capability is off.

## Out of Scope

- Workspace switcher, token list, admin settings API (later `M16-01` PRs).
- Removing the MCP adapter check. It stays: MCP tools such as `macy_decide_draft` belong to `editorial-pipeline`, but the same services also serve the core Draft Studio.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `capabilities`: Capability flags are an authorization boundary in `engine.services` for every surface.
