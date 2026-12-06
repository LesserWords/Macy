# M14-03: Guided "Connect Your AI" Wizard, Starter Prompts & Remote MCP Smoke

## Why
Non-technical marketers need a guided **Connect Your AI** page in the Web UI with 1-click URL copy for Claude/ChatGPT, self-service personal access tokens for Antigravity/Cursor, and plain-language marketing starter prompts (`ADR-038`), while Solo Pocket users with `remote-mcp` disabled see only the lightweight local `stdio` setup.

## What Changes
1. Add the capability-aware **Connect Your AI** (`connect_ai`) view in `app.py` with `pt-BR` and `en-US` translations (`locales/{pt_BR,en_US}/LC_MESSAGES/messages.{po,mo}`).
2. Extend `scripts/post_deploy_smoke.py --check-mcp` to verify RFC 9728 `/.well-known/oauth-protected-resource` metadata alongside `401` / authenticated tool execution.
3. Add `tests/test_m14_03_connect_ai_ui.py` and offline E2E (`tests/e2e/test_m14_03_remote_mcp_e2e.py`) covering RFC 9728 discovery -> PKCE login -> `macy_audit_url` as `editor`.
4. Update `docs/guides/user-guide.md`, `docs/features/F21-mcp-server.md`, and `docs/adr/ADR-038-remote-mcp-oauth21-and-user-tokens.md` (`Accepted`) in ~80% ASD-STE100 style with Mermaid diagrams.
