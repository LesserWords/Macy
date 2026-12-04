## ADDED Requirements

### Requirement: Per-user RBAC TokenVerifier on streamable-http and stateless stdio isolation
When `remote-mcp` is enabled, `streamable-http` SHALL verify `macy_pat_...` Bearer tokens per user, bind the verified `user_id`, `role`, and `workspace_id` to the request without allowing `actor_email` overrides, and enforce `ADR-037` RBAC on tool execution, while `macy mcp --transport stdio --stateless` executes with zero database or OAuth imports (`ADR-038`).

#### Scenario: Editor vs viewer RBAC and revoked token rejection over streamable-http
- **WHEN** an `editor` calls `macy_decide_topic` with their `macy_pat_...` token, a `viewer` calls `macy_decide_topic` with theirs, or a revoked token calls `/mcp`
- **THEN** the `editor` succeeds, the `viewer` receives `PERMISSION_DENIED`, any `actor_email` override is rejected with `PERMISSION_DENIED`, and the revoked token receives HTTP `401`
