# M15-02 Design

- **Capability & Role Navigation:** `AppShell` filters sidebar items by `enabledCapabilities` (`editorial-pipeline`, `seo-audit`, `team-collab`, `remote-mcp`) and renders **Workspace Settings** only when `role === "admin"`.
- **i18n Parity (`react-i18next`):** `web/src/locales/en-US.json` and `web/src/locales/pt-BR.json` maintain identical key sets, enforced by `i18n.test.ts`.
- **Zero Node Runtime in Prod:** `infra/Dockerfile` builds `web/dist` in `web-builder` and copies only static files into `runtime`. `engine/api/app.py` mounts `web/dist` when the directory exists.
