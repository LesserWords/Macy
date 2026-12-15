# Design

## Context

Studio (`ADR-036`) keeps the current screen in React state only. The Settings deck unmounts a panel when you leave it, so its form state is lost. The integrations API already returns `last_test_ok` and `last_tested_at`; the campaign already holds `run_cap_usd`.

## Decisions

1. **Campaign draft lives in `sessionStorage`.** A small hook keeps the form values per campaign. Saving clears it. The form compares the draft with the saved campaign to show **Unsaved changes**.
2. **Paths come from a fixed table in `lib/routes.ts`.** `pushState` on navigation, `popstate` on Back, parse on load. Slugs follow the owner's review (Portuguese). No router library.
3. **`engine/api` falls back to `index.html`.** A `StaticFiles` subclass returns `index.html` on a 404 for a path without a file extension and outside `api/`. API 404s stay JSON.
4. **Readiness data loads with the workspace.** Home reads sources, brand, apps, and campaign with the same `GET` routes Settings uses.
5. **Status is never colour only.** Each app state has a word, an icon, and a colour token.

```mermaid
flowchart LR
    U["URL path"] -->|"parse on load and popstate"| S["tab + settings panel + draft id"]
    S -->|"pushState on navigate"| U
    R["GET /configuracoes/fontes"] --> F["SPA fallback: index.html"]
```

## Risks

- **A deep link to a hidden screen.** Mitigation: an unknown or hidden path shows Home.
- **Stale draft after another admin saves.** Mitigation: the draft key includes the saved campaign values; a new save makes a new key.
