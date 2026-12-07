# ADR-042: Capability Flags Are an Authorization Boundary Enforced in `engine.services`

**Status:** Accepted (2026-12-05) · **Date:** 2026-12-05 · **Deciders:** Product owner
**Related:** features `F01`, `F19`, `F21`, `F22`, `ADR-029`, `ADR-037`, `ADR-038` · Issue #38

> **Reference:** [ADR-029](ADR-029-capability-plugins-and-switchboard.md) · [ADR-037](ADR-037-team-rbac-and-magic-invites.md) · [H1 Plan](../plans/H1.md#h1-03)

## Context
`ADR-029` lets each workspace switch capabilities (`team-collab`, `remote-mcp`, `seo-audit`, …) on or off. Enforcement is uneven today:

| Surface | Checks capability per workspace? |
|---|---|
| MCP tool calls (`engine/mcp/auth.py`) | Yes (`CAPABILITY_DISABLED`) |
| `engine.services` | Only `remote-mcp` (token verification) and `team-collab` (delegated Gate 1) |
| Streamlit UI | Hides screens; does not block calls |
| FastAPI Studio API, CLI | No |

So with `team-collab` off, invites and role changes still work through the services; with `seo-audit` off, audits still run through the Studio API or CLI. Each new surface must remember to copy the MCP check.

## Options considered
| Option | Complexity | Fit |
|---|---|---|
| **A. Capabilities are an authorization boundary. `engine.services` checks the owning capability in the same step as the `H1-02` role check, from one action → capability map. Surfaces only hide UI.** (recommended) | Low | One place for every surface; contract-testable like `ACTION_ROLES` |
| B. Capabilities are UI toggles only; document that hidden ≠ blocked | Very low | Admins expect "off" to mean off; MCP already blocks, so behaviour would differ by surface |
| C. Enforce only security-relevant capabilities (`team-collab`, `remote-mcp`) | Low | Two rules to explain; feature bundles still leak through new surfaces |

## Decision
Select **Option A**.

1. **One map:** Add `ACTION_CAPABILITY` next to `ACTION_ROLES` in `engine/services.py`, built from capability manifests where possible (`mcp_tools` → service name). Actions owned by `core-compliance` need no entry.
2. **One check:** `_authorize` checks role, then capability. A disabled capability raises a typed `CapabilityDisabled` (subclass of `PermissionError`), which MCP maps to `CAPABILITY_DISABLED` and the Studio API to HTTP 403.
3. **Workspace-less runs** (CLI and stateless MCP audits with no `workspace_id`) skip both checks, as in `H1-02`.
4. **Contract test:** Every service that a capability manifest owns has an `ACTION_CAPABILITY` entry; each is denied when its capability is off.
5. **MCP adapter check** stays as a fast path until the contract test passes, then is removed.

## Consequences
- Easier: "Off" means off on every surface; new surfaces inherit enforcement.
- Harder: One extra config read per call (same connection as the role check); disabling a capability now breaks scripts that relied on hidden-but-callable services.

## Revisit when
Capabilities become paid entitlements that need metering or grace periods.

## Action items
- [x] `M16-01` — Add `ACTION_CAPABILITY`, `CapabilityDisabled`, and the contract test; map errors in MCP and Studio API

## Implementation notes (`M16-01`, 2026-12-06)
- The map comes from a new manifest field, `CapabilityManifest.services`, not from `mcp_tools`. Some MCP tools of `editorial-pipeline` (`macy_decide_draft`, `macy_list_drafts_awaiting_approval`) call services that also serve the core Draft Studio, so a tool→service map would block core screens.
- Decision 5: the MCP adapter check stays. It is stricter than the service map for those tools. Remove it only if the tool and service ownership become equal.
- Clean-up actions stay open when a capability is off: list and revoke invites, remove members, list and revoke personal tokens.
