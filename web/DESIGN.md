---
version: alpha
name: Macy Proof Room
description: Calm editorial desk for reviewing AI-sourced topics and drafts. Read first, decide fast, type rarely.
colors:
  primary: "#2D4FD6"
  primary-hover: "#2240B4"
  on-primary: "#FFFFFF"
  neutral: "#EDF0F3"
  surface: "#FFFFFF"
  surface-sunk: "#E3E8ED"
  on-surface: "#18212B"
  on-surface-muted: "#56616E"
  rule: "#D5DBE2"
  sourced: "#136B42"
  sourced-soft: "#E3F3EA"
  query: "#A3560C"
  query-soft: "#FBEEDD"
  strike: "#B8322B"
  strike-soft: "#FBE6E4"
  workspace-indigo: "#3b4cb8"
  workspace-teal: "#0f766e"
  workspace-forest: "#2f6b2f"
  workspace-ochre: "#8a6100"
  workspace-rust: "#b4471f"
  workspace-crimson: "#a8204a"
  workspace-violet: "#6d3fc0"
  workspace-slate: "#475569"
typography:
  display:
    fontFamily: Source Serif 4 Variable
    fontSize: 32px
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: -0.01em
  headline:
    fontFamily: Source Serif 4 Variable
    fontSize: 22px
    fontWeight: 600
    lineHeight: 1.25
  card-title:
    fontFamily: Source Serif 4 Variable
    fontSize: 17px
    fontWeight: 600
    lineHeight: 1.3
  count:
    fontFamily: Source Serif 4 Variable
    fontSize: 28px
    fontWeight: 500
    lineHeight: 1
    fontFeature: "\"lnum\", \"tnum\""
  body:
    fontFamily: Public Sans Variable
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.55
  reading:
    fontFamily: Source Serif 4 Variable
    fontSize: 18px
    fontWeight: 400
    lineHeight: 1.65
  label:
    fontFamily: Public Sans Variable
    fontSize: 13px
    fontWeight: 600
    lineHeight: 1.3
  meta:
    fontFamily: Public Sans Variable
    fontSize: 12px
    fontWeight: 500
    lineHeight: 1.35
rounded:
  sm: 6px
  md: 10px
  lg: 16px
  full: 9999px
spacing:
  hair: 4px
  tight: 8px
  snug: 12px
  gutter: 20px
  section: 32px
components:
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    typography: "{typography.card-title}"
    rounded: "{rounded.md}"
    padding: 12px
  lane:
    backgroundColor: "{colors.surface-sunk}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.lg}"
    padding: 8px
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: 8px 14px
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  chip-sourced:
    backgroundColor: "{colors.sourced-soft}"
    textColor: "{colors.sourced}"
    typography: "{typography.meta}"
    rounded: "{rounded.full}"
  chip-query:
    backgroundColor: "{colors.query-soft}"
    textColor: "{colors.query}"
    typography: "{typography.meta}"
    rounded: "{rounded.full}"
  chip-strike:
    backgroundColor: "{colors.strike-soft}"
    textColor: "{colors.strike}"
    typography: "{typography.meta}"
    rounded: "{rounded.full}"
  divider:
    backgroundColor: "{colors.rule}"
  page:
    backgroundColor: "{colors.neutral}"
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.body}"
---

# Macy Proof Room

## Overview

Macy is an editorial desk. AI proposes topics and writes sourced drafts; a person approves at two gates.
The user mostly reads, checks and moves work forward. Typing is rare.

The look borrows from a proofing room: cool paper, deep ink, a blue pencil for the one action that matters,
and three proof marks (sourced, query, strike) that tell status before any text is read.

Principles:

1. **Glance, then act.** Every card says its state through its left spine colour and fill. Text is the second read.
2. **One screen.** The Desk shows the whole pipeline as lanes. No page needs scrolling to know what waits for you.
3. **Fields are secondary.** Forms stay folded behind a card until the user opens them. Read mode is the default.
4. **Motion explains change.** Cards move between lanes and grow into detail views. Nothing animates on its own after load.

Basis: the format is Google Labs `DESIGN.md` (Apache-2.0). The calm hairline-card rhythm takes cues from the free
Notion analysis on getdesign.md, rebuilt with open fonts and an original palette.

## Colors

- **Primary (#2D4FD6):** blue pencil. Only for the main action on a card or screen, links and focus rings.
- **Neutral (#EDF0F3):** cool paper canvas. Never cream.
- **Surface (#FFFFFF):** cards and the reading sheet.
- **Surface sunk (#E3E8ED):** lane wells that cards sit in.
- **On surface (#18212B):** deep ink for titles and body.
- **On surface muted (#56616E):** graphite for meta and secondary text.
- **Rule (#D5DBE2):** 1px hairlines. Cards have a hairline, not a shadow.
- **Sourced (#136B42):** verified, approved, published.
- **Query (#A3560C):** needs attention or a decision.
- **Strike (#B8322B):** skipped, failed, no source.
- **Workspace marks (`workspace-indigo` through `workspace-slate`):** identify the open workspace in the top bar; never behind text, always beside the name.

Each proof mark has a `-soft` tint for chip backgrounds. Status is never colour alone: chips carry a word, spines carry an icon on hover.

## Typography

- **Source Serif 4** (OFL) for anything that is the content: card titles, lane counts, the article in read mode.
- **Public Sans** (OFL) for interface: labels, buttons, meta, forms.
- Sentence case everywhere. No all-caps labels. Numbers use lining tabular figures.
- Reading measure stays under 70 characters.

## Layout

- Top bar: for members of two or more workspaces, a workspace strip with tabs sits above the screen tabs; destinations as compact tabs with live counts, language. No sidebar, so lanes get the width.
- Desk: five lanes in one row (Ideas, Writing, Your review, Ready, Published). Lanes scroll sideways with snap on narrow screens.
- Detail views open as a reading sheet (max 72ch) with a slim fact panel beside it.
- Left aligned. 8px rhythm: `tight` (8px) card gap, `snug` (12px) lane gap, `gutter` to `section` (20–32px) page padding.
- Spacing names never reuse Tailwind size words (`xs`, `sm`, `md`, `lg`, `xl`): Tailwind v4 would let them override `max-w-sm` and friends.

## Elevation & Depth

- Level 0: cards on lanes, hairline `rule`, no shadow.
- Level 1: dialogs and the sticky decision bar only, `0 12px 32px rgb(24 33 43 / 0.14)`.

## Shapes

- 6px buttons and inputs, 10px cards, 16px lanes and panels, full pills for chips.
- The card spine is a 4px left bar, square on the inside edge.

## Motion

Tokens (CSS custom properties in `src/index.css`; the 0.4 CLI does not export motion yet):

| Token | Duration | Easing |
|---|---|---|
| `state-change` | 140ms | ease-out |
| `surface-enter` | 240ms | cubic-bezier(0.2, 0.8, 0.2, 1) |
| `card-move` | 320ms | cubic-bezier(0.2, 0.8, 0.2, 1) |

- `card-move`: View Transitions API morphs a card from lane to lane, and from a card into its detail view.
- `surface-enter`: the Desk lanes settle in once on first load, staggered 40ms.
- `state-change`: hover and press colour changes only.
- `prefers-reduced-motion: reduce` turns every transition off. Browsers without View Transitions update instantly.

## Voice & Content Strategy

- Name things by the job: "Your review", not "Gate 2".
- Buttons say what happens: "Approve", "Skip", "Publish".
- Empty lanes invite the next step in five words or fewer.

## Components

- **Card:** spine + serif title + one meta line + at most two icon actions. Click opens detail.
- **Lane:** sunk well, title and serif count on top, cards stacked.
- **Chip:** pill with a proof-mark colour and a word.
- **Settings tile:** a card that shows one summary line; opening it reveals the form.
- **Workspace tab:** a button in the workspace strip with a ringed colour mark and name; the open tab adds a white surface, dark ring, bold text, and 4px left colour spine.

## Do's and Don'ts

- Do keep one primary button per screen.
- Do show counts before lists.
- Don't put a form on screen until the user asks to edit.
- Don't add shadows to cards or animate on hover beyond colour.
- Don't use colour as the only status signal.
