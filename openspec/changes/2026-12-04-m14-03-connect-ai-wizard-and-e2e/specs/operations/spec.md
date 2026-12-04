## ADDED Requirements

### Requirement: Remote MCP smoke check verifies RFC 9728 discovery
`scripts/post_deploy_smoke.py --check-mcp` SHALL verify that `GET /.well-known/oauth-protected-resource` returns HTTP `200` with `resource` and `authorization_servers` metadata in addition to `401` unauthenticated `/mcp` and authenticated tool execution (`ADR-038`).

#### Scenario: Smoke check validates RFC 9728 protected resource metadata
- **WHEN** `check_mcp_smoke()` runs against a running `streamable-http` MCP server
- **THEN** it confirms `401` on unauthenticated `POST /mcp`, `200` with valid `resource` and `authorization_servers` on `GET /.well-known/oauth-protected-resource`, and `200` on authenticated `macy_list_workspaces`
