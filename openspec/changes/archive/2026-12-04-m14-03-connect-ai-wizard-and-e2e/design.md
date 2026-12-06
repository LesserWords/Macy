# M14-03 Design

- **Capability-aware UI (`build_connect_ai_view_model`):** Pure helper in `app.py` returns `mode="stdio"` when `remote-mcp` is disabled (local `macy mcp --transport stdio` snippet) and `mode="remote"` with 3 tabs (*Claude / ChatGPT URL*, *Antigravity / Cursor Token*, *Starter Prompts*) when `remote-mcp` is enabled.
- **i18n:** All new UI labels and starter prompt titles are wrapped in `_()` and compiled in both `en_US` and `pt_BR` `.po`/`.mo` catalogs (`scripts/check_translations.py` clean).
- **Smoke & E2E:** `check_mcp_smoke` verifies `GET /.well-known/oauth-protected-resource` (`200` + JSON `resource`/`authorization_servers`), and offline E2E drives RFC 9728 discovery -> PKCE login -> `macy_audit_url` as `editor`.
