# M14-01 Design

- **Zero-bloat isolation:** `remote-mcp` defaults to `default_enabled = False`. `macy mcp --transport stdio --stateless` bypasses DB/OAuth modules completely.
- **Per-user PATs (`macy_pat_...`):** Raw tokens are returned once at creation; only SHA-256 hex digests (`token_hash`) and short display prefixes (`token_prefix`) persist in `user_mcp_tokens`.
- **RBAC + Tenant Scoping:** `verify_user_mcp_token` joins `user_mcp_tokens`, `users`, and `memberships` (`workspace_id`, `user_id`), and checks that `remote-mcp` is enabled in `workspaces.config.enabled_capabilities`. Removing membership or revoking the token immediately yields HTTP `401`.
- **Identity pinning:** HTTP requests authenticated via a PAT bind a request-scoped `ContextVar` actor (`ResolvedActor(source="user_pat")`) and bound `workspace_id`; tool calls cannot override `actor_email` or `actor_user_id` (`PERMISSION_DENIED`) and cannot access other workspaces.
