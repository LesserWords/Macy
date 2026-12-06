# Design — `H2-02` Deployed-Shape Smoke

| Probe | Route | Expected owner and answer |
|---|---|---|
| Protected-resource metadata | `GET /.well-known/oauth-protected-resource` | `mcp`: `200` JSON, HTTPS `authorization_servers` |
| MCP challenge | `POST /mcp` | `mcp`: `401` with RFC 9728 `resource_metadata` |
| Authorization-server metadata | `GET /.well-known/oauth-authorization-server` | `studio`: `200` JSON, HTTPS `issuer` |
| OAuth register | `POST /oauth/register` | `studio`: `400` or `201` JSON |
| Studio API | `GET /api/v1/auth/me` | `studio`: `401` JSON |
| Studio SPA | `GET /studio/` | `studio`: HTML titled `Macy Studio` |
| Streamlit | `GET /_stcore/health` | `app`: `200 ok` |

- Probes identify the upstream by status, content type, and body markers. Streamlit answers any unknown path with `200` HTML, so every Studio probe requires JSON or the `Macy Studio` title.
- Pocket probes `GET /healthz` and `POST /mcp` (`401`, personal access tokens only, `ADR-041`).
- Each boot and probe step uses `continue-on-error`, so the job always prints status and logs; a final step fails the job when any step failed.

## Red evidence on `dev` (2026-12-05)
- Team: 6 of 7 probes fail. `mcp` restarts (`MCP_AUTH_TOKEN must be configured … in staging or production`); Caddy sends OAuth and API routes to Streamlit; `worker` runs `python -m engine` without `--worker`, exits, and restarts.
- Pocket `--profile mcp`: `mcp` restarts (`password authentication failed for user "app"`).
