## ADDED Requirements

### Requirement: Capability-aware Connect Your AI wizard in Admin UI
The Admin UI SHALL provide a **Connect Your AI** (`connect_ai`) screen that renders a local `stdio` configuration snippet when `remote-mcp` is disabled, and renders three guided remote tabs (*Claude / ChatGPT URL*, *Antigravity / Cursor Token*, *Starter Prompts*) when `remote-mcp` is enabled, with full `pt-BR` and `en-US` translations (`ADR-038`).

#### Scenario: Connect Your AI switches between stdio and 3-tab remote wizard
- **WHEN** `build_connect_ai_view_model()` evaluates a workspace with `remote-mcp` disabled vs enabled
- **THEN** the disabled workspace receives `mode = "stdio"` with a local `stdio` snippet, and the enabled workspace receives `mode = "remote"` with tabs for Claude/ChatGPT URL, Antigravity/Cursor PAT management, and marketing starter prompts
