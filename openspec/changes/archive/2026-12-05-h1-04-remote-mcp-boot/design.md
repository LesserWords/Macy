# Design — `H1-04` Remote MCP Boot

> **Reference:** [ADR-040](../../../../docs/adr/ADR-040-unified-identity-and-oauth-authorization-server.md) · [ADR-041](../../../../docs/adr/ADR-041-studio-serving-topology.md) · [H1 plan](../../../../docs/plans/H1.md#h1-04) · issue #38

```mermaid
flowchart LR
    Client["AI client"] --> Caddy{"Caddy"}
    Caddy -->|"/mcp*, protected-resource metadata"| MCP["mcp:8765\nresource server"]
    Caddy -->|"/api/*, /oauth/*, /studio/*, AS metadata"| Studio["studio:8000\nauthorization server"]
    Caddy -->|"everything else"| App["app:8501 Streamlit"]
    MCP -. "authorization_servers = issuer" .-> Studio
```

| Setting | Issuer | OAuth |
|---|---|---|
| `MCP_PUBLIC_URL=https://x` | `https://x` | On |
| `DOMAIN=x` only | `https://x` | On |
| neither (Pocket) | none | Off: personal access tokens only |
| `MCP_PUBLIC_URL=http://x` (non-loopback) | — | Startup stops |

- The MCP SDK places OAuth endpoints at the issuer root. `build_authorization_server_routes` re-mounts them under `/oauth` and rebuilds the RFC 8414 metadata with `/oauth/...` endpoints, so the issuer stays the bare origin that the protected-resource metadata names.
- Both apps call `resolve_issuer()` on the same environment (`DOMAIN`, `MCP_PUBLIC_URL`), so they agree on the issuer.
- `tests/oauth_stack.py` routes paths like the Caddyfile so the existing OAuth 2.1 tests run against both apps.
- ADR-041 §5 says startup fails when OAuth is on and no HTTPS origin is set. Here OAuth is on only when an origin exists; an explicit plain-HTTP origin stops startup.

## Red Evidence (local, stub `resolve_issuer()` returns `None`)

```text
FAILED tests/test_h1_04_remote_mcp_boot.py::test_issuer_comes_from_public_https_origin[env0-https://mcp.example.com]
FAILED tests/test_h1_04_remote_mcp_boot.py::test_issuer_comes_from_public_https_origin[env1-https://macy.example.com]
FAILED tests/test_h1_04_remote_mcp_boot.py::test_issuer_comes_from_public_https_origin[env2-https://a.example]
FAILED tests/test_h1_04_remote_mcp_boot.py::test_issuer_comes_from_public_https_origin[env3-http://127.0.0.1:8765]
FAILED tests/test_h1_04_remote_mcp_boot.py::test_plain_http_public_url_stops_startup
FAILED tests/test_h1_04_remote_mcp_boot.py::test_studio_api_is_the_authorization_server
FAILED tests/test_h1_04_remote_mcp_boot.py::test_studio_spa_is_served_under_studio_path
FAILED tests/test_h1_04_remote_mcp_boot.py::test_mcp_app_is_resource_server_only
FAILED tests/test_h1_04_remote_mcp_boot.py::test_mcp_app_without_issuer_uses_tokens_only
FAILED tests/test_h1_04_remote_mcp_boot.py::test_production_boots_with_per_user_auth_only
FAILED tests/test_h1_04_remote_mcp_boot.py::test_caddy_routes_follow_adr_041
FAILED tests/test_h1_04_remote_mcp_boot.py::test_stacks_run_studio_and_a_polling_worker[compose.yaml]
FAILED tests/test_h1_04_remote_mcp_boot.py::test_stacks_run_studio_and_a_polling_worker[compose.team.yaml]
FAILED tests/test_h1_04_remote_mcp_boot.py::test_team_stack_enables_remote_mcp_and_migrates_at_boot
FAILED tests/test_h1_04_remote_mcp_boot.py::test_pocket_mcp_waits_for_migrated_database
```
