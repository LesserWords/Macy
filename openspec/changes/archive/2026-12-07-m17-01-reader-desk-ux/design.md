# Design

## Context

Studio (`ADR-036`) is React 19 + Tailwind v4 with no component kit. Every screen used stock slate classes. Users review AI output at two gates (`F10`, `F15`); they rarely type.

## Decisions

1. **Token source is `web/DESIGN.md`.** `npm --prefix web run tokens` lints it and writes `src/design-tokens.css` (Tailwind v4 `@theme`). CI lints the file; `tests/test_m17_01_design_tokens.py` fails when the CSS drifts from the YAML. The 0.4 CLI does not export motion, so motion tokens live in `index.css`.
2. **Older screens restyle through a palette remap.** `index.css` maps `slate`, `emerald`, `amber`, `rose`, and `red` onto the Proof Room tokens. New code uses semantic tokens.
3. **Status reads before text.** Each card has a 4px spine: colour is the stage or match, height is the score. Chips repeat the state in words, so colour is never the only signal.
4. **Motion uses the View Transitions API.** `withTransition()` wraps the state update in `flushSync`; cards carry a unique `view-transition-name`. No library. Browsers without the API, and `prefers-reduced-motion: reduce`, update at once.
5. **Reader view renders Markdown in React, not HTML.** A small parser builds elements for headings, lists, quotes, code, emphasis, and links. Only `http`, `https`, and `mailto` links render as anchors, so draft text cannot inject script.
6. **Faster decisions stay on the client.** Approve recommended, bulk decisions, and Approve & next call the existing decide routes in sequence. Decided cards leave the list at once; the next load confirms.
7. **The publish confirmation is a native `<dialog>`.** `showModal()` traps focus and `Escape` closes it.

```mermaid
flowchart LR
    D["DESIGN.md"] -->|"designmd lint + export"| T["design-tokens.css"]
    T --> I["index.css: fonts, remap, card, lane, motion"]
    I --> S["Desk, Ideas, Studio, SEO, Connect AI, Settings"]
```

## Risks

- **API rejects approvals over the weekly quota.** Mitigation: Approve recommended only sends ideas the API flags `is_recommended`, which already respects the quota.
- **Claim text differs from body text.** Mitigation: markers appear only on exact matches; the fact panel still lists every claim.
- **Font weight in the image.** Fontsource adds about 200 kB of `woff2` to `web/dist`; no runtime dependency.
