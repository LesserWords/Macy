# Proposal

**Plan Item:** `M17-01` — Reader-first Studio desk (replaces the Mobbin pass)
**Issue:** #98 (part of #29)
**Features:** `F19`, `F22`
**ADRs:** `ADR-036`, `ADR-044`

## Why

Studio users mostly read, check, and move work forward. Today every screen is a form or a plain list: drafts open as text fields, ideas hide their reasons, and each approval needs several clicks. `M17-01` named Mobbin, a paid tool; the owner uses only open tools.

## What Changes

- **Design system:** `web/DESIGN.md` (Google Labs format, Apache-2.0) is the token source; its CLI lints it and exports `web/src/design-tokens.css`. Source Serif 4 and Public Sans (OFL) are bundled. `ADR-044` records the choice.
- **A1 Desk:** Home shows the pipeline as lanes (Ideas, Writing, Your review, Ready, Published) with counts, a budget meter, and a first-run card.
- **A2 Content Ideas:** cards show headline, summary, source, and date; **Why this score?** lists the six criteria with evidence; **Approve recommended**, bulk approve or skip, and keyboard triage (`J`/`K`/`A`/`S`).
- **A3 Draft Studio:** reading mode by default with full Markdown and numbered claim markers; a sticky decision bar with **Approve**, **Approve & next**, and **Publish**; **Ask AI to fix all**; a native modal dialog; fields only after **Edit text**.
- **A4 Site & SEO Health:** grade, **Top 3 fixes**, then category meters.
- **A5 Connect AI:** a 3-step checklist with copy buttons and a **Copied** message, in Solo and Team mode.
- **Settings:** a deck of tiles with one summary line each; a form opens only on demand.
- **Motion:** View Transitions move cards between lanes and into detail; reduced motion turns it off.
- **Release-check findings (#97):** quick setup names and descriptions come from the Studio catalogue (`pt-BR`/`en-US`); **Runs** refreshes while a run is queued or running.
- **Accessibility gate:** J-STUDIO runs `axe-core` on the five views and allows zero serious or critical violations.

## Out of Scope

- `M17-02` Railway, `M17-03` hallway test.
- Lighthouse score: needs a new tool; the axe gate covers the plan's accessibility check.
- API or database changes: the Studio uses fields the API already returns.
- Undo for decisions: needs an API change.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Desk, reading-first Draft Studio, faster Gate 1 and Gate 2, Settings deck, design tokens, motion, and accessibility gate.
