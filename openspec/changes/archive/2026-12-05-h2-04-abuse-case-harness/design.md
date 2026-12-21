# Design — `H2-04` Abuse-Case Contract Harness

> **Reference:** [H2 plan](../../../../docs/plans/H2.md#h2-04) · [ADR-037](../../../../docs/adr/ADR-037-team-rbac-and-magic-invites.md) · [ADR-042](../../../../docs/adr/ADR-042-capability-enforcement-in-services.md) · issue #43

```mermaid
flowchart LR
    DB["engine/db.py functions"] --> SQL{"SQL writes credential table?"}
    SQL -- "Yes" --> W["db writers"]
    W --> S["engine/services.py public functions that call them (transitive)"]
    S --> C{"in CREDENTIAL_WRITERS?"}
    C -- "No" --> Fail["completeness test fails"]
    C -- "Yes" --> K["proof-kind test"]
```

| Proof kind | Check |
|---|---|
| `actor` | Name is in `services.ACTION_ROLES`, so `_authorized` checks role and tenant; the tenant sweep covers it. |
| `secret` | A wrong token or password does not succeed. |
| `oauth-provider` | Only `engine/mcp/oauth.py` calls it (after the MCP SDK checks client and PKCE). |
| `operator` | No caller in `engine/api/`, `engine/mcp/`, or `app.py`. |
| `first-boot` | Refuses once a workspace exists. |

- Credential tables: `workspace_invites`, `user_mcp_tokens`, `mcp_oauth_clients`, `mcp_oauth_grants`, and `users.password_hash`.
- The tenant sweep reuses `call_as`: the owner of workspace A calls each action on workspace B and must get `PermissionError`.
- Result: the harness found no broken service, so this change has no `engine/` diff.

## Red Evidence (empty `CREDENTIAL_WRITERS`)

```text
FAILED tests/contracts/test_abuse_cases.py::test_every_credential_writer_is_classified  (14 unclassified)
FAILED tests/contracts/test_abuse_cases.py::test_actor_writers_use_the_action_policy[<none>]
FAILED tests/contracts/test_abuse_cases.py::test_oauth_writers_are_called_only_by_the_provider[<none>]
```
