# Design

## Context

Connect AI is a tab today. Opening it renders Home behind the drawer and drops SEO results. The drawer is a plain `div`: `Escape` works only with focus inside, and a click outside does nothing.

## Decisions

1. **Connect AI is a native `<dialog>` opened with `showModal()`.** The browser moves focus in, traps it, dims the backdrop, and fires `cancel` on `Escape`. A click on the backdrop targets the dialog itself and closes it. jsdom falls back to `open`, like the publish dialog (`M17-01`).
2. **Connect AI is not a screen.** The menu button opens the modal and keeps the current tab and path. `/conectar-ia` still opens it over Home.
3. **The MCP warning is client-side.** Studio compares the `mcp_url` origin with `window.location.origin` and checks for a loopback host.
4. **Switches are checkboxes with `role="switch"`.** No new dependency.
5. **The language menu is a native `<select>`.**

```mermaid
flowchart LR
    N["Menu: Connect AI"] -->|"showModal"| D["Dialog over current screen"]
    D -->|"Escape, backdrop click, Close"| S["Same screen, same state"]
```

## Risks

- **Browsers without `showModal`.** Mitigation: fall back to `open`, as the publish dialog does.
