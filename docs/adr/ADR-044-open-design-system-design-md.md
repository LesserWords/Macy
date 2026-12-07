# ADR-044: Open Design System from `DESIGN.md` for a Reading-First Studio

**Status:** Accepted · **Date:** 2026-12-07 · **Deciders:** Product owner (asked for open tools only, issue #98)
**Amends:** [ADR-036](ADR-036-marketing-studio-react-fastapi.md) (Studio look, layout, and motion)
**Related:** features F19, F22, ADR-036, ADR-043, [M17-01](../plans/M17.md#m17-01)

> **Reference:** [`web/DESIGN.md`](../../web/DESIGN.md) · [Google Labs DESIGN.md format](https://github.com/google-labs-code/design.md) (Apache-2.0) · [M17 plan](../plans/M17.md) · issue #98 (part of #29)

## Context
The `M17-01` plan used Mobbin to benchmark the five Studio screens. Mobbin is a paid tool. The owner allows open tools only. Studio users read and decide: they approve ideas, read drafts, check facts, and move work. They seldom type. Before `M17-01`, Studio showed forms first, hid scores behind **Advanced details**, and opened drafts in edit fields. Colours and type were stock Tailwind values with no single source.

## Options considered
| Option | Cost | Licence | Fit |
|---|---|---|---|
| A. Mobbin benchmark (plan before `M17-01`) | Paid | Proprietary | Not allowed |
| B. Copy a design from `getdesign.md` | Free | No reuse licence | Reference only |
| **C. Own `web/DESIGN.md` in the Google Labs format, linted and exported by its pinned CLI, with Fontsource fonts** (chosen) | Free | Apache-2.0 CLI, OFL fonts | One token source that people and agents read |

## Decision
1. `web/DESIGN.md` ("Macy Proof Room") is the only source of Studio colours, type, radii, and spacing. `npm --prefix web run tokens` lints it and writes `web/src/design-tokens.css` with `npx -p @google/design.md@0.4.0`. The CLI is not a dependency. CI lints the file in the `web` job.
2. Spacing token names never reuse Tailwind size words (`xs`, `sm`, `md`, `lg`, `xl`). Tailwind v4 reads `--spacing-sm` for `max-w-sm`, so such names shrink layouts.
3. Fonts are Source Serif 4 (reading) and Public Sans (interface) from Fontsource, bundled in `web/dist`. Studio loads no font CDN.
4. Studio is reading-first: cards and lanes show status, score, and the next decision; forms open only on request (**Edit text**, Settings tiles).
5. Motion answers a user action through the View Transitions API, plus one Desk entrance. Reduced motion and browsers without the API update at once.
6. The accessibility gate is `axe-core` in J-STUDIO (zero serious or critical violations). Lighthouse needs a new tool; add it only if the owner asks for the score.

```mermaid
flowchart LR
    MD["web/DESIGN.md"] -->|"designmd lint (CI)"| Lint["0 errors"]
    MD -->|"npm run tokens"| CSS["design-tokens.css"]
    CSS --> TW["Tailwind v4 @theme"]
    Fonts["Fontsource (OFL)"] --> TW
    TW --> SPA["web/dist"]
    SPA -->|"J-STUDIO + axe"| Gate["0 serious violations"]
```

## Consequences
- Easier: One file states the look. Agents and people change tokens in one place. Tests catch drift between `DESIGN.md` and the generated CSS.
- Easier: Members read and decide with fewer clicks (Desk lanes, **Approve recommended**, `J`/`K`/`A`/`S` keys, **Approve & next**).
- Harder: The CLI is at version `0.4.0` and does not export motion tokens, so motion values live in `web/src/index.css` next to a table in `DESIGN.md`.
- Harder: Older screens keep stock Tailwind class names; `index.css` remaps those palettes onto the tokens.

## Revisit when
- The `@google/design.md` format reaches `1.0` or exports motion tokens, or
- The owner asks for a Lighthouse score or a second theme (for example dark mode).

## Action items
- [x] M17-01 — Add `web/DESIGN.md`, `npm run tokens`, the CI lint step, Fontsource fonts, the axe gate, and the reader desk journey.
