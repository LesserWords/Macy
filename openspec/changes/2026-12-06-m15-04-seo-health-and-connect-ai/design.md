# Design — `M15-04` Site & SEO Health and Connect AI

## Flow

```mermaid
flowchart LR
    Nav["AppShell nav"] -->|seo| Seo["SeoHealth.tsx"]
    Seo -->|POST /api/v1/audits/url| Audit["services.run_url_audit"]
    Nav -->|connect_ai| Drawer["ConnectAIDrawer.tsx"]
    Drawer -->|GET /api/v1/mcp/connect| Url["resolve_issuer + /mcp"]
    Drawer -->|POST /api/v1/mcp/tokens| Pat["services.create_user_mcp_token"]
```

## Decisions

1. **Top 3 fixes in the browser.** The audit report already has every check with status, score, category weight, and recommendation. The screen sorts them; the API does not change.
2. **One source for the MCP URL.** `GET /api/v1/mcp/connect` uses `resolve_issuer`, the same origin the OAuth metadata uses. The browser never guesses a host.
3. **Mode from capabilities.** The drawer reads `enabled_capabilities` from `/api/v1/home`. `remote-mcp` off → `stdio` only. On but no public origin → `stdio` plus a note.
4. **Token shown once.** The new personal token shows in the drawer until it closes. Nothing stores it in the browser.

## Threat Model

- **Trust boundary:** browser → `engine/api` (session + CSRF) → `engine.services`.
- **Assets:** personal MCP tokens, audit spend.
- **Abuse cases:** a `viewer` creates a token → the existing `H1-02` policy decides (unchanged); the MCP URL comes from server config, never from the request `Host` header; the token is not written to `localStorage`.
