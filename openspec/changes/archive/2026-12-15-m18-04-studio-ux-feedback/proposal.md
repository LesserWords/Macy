# Proposal

**Plan Item:** `M18-04` — Studio UX review fixes (yellow findings)
**Issue:** #124
**Features:** `F19`, `F22`
**ADRs:** `ADR-036`, `ADR-041`, `ADR-044`

## Why

The owner's UX review of 2026-12-15 lists feedback and clarity faults. `M18-03` (#117) fixed the red and green findings. This change fixes the yellow ones.

## What Changes

- **Y1 Connect AI over the screen:** Connect AI opens as a modal over the current screen. The screen behind keeps its state.
- **Y2 Modal behaviour:** focus moves into the panel. `Escape` and a click outside close it. The background is dimmed.
- **Y3 MCP address check:** Connect AI warns when the MCP address has another origin than Studio. It also warns that cloud AI services cannot reach `localhost`.
- **Y4 Short menu:** the menu says Ideas, Drafts, SEO, and Settings, so no item is cut off.
- **Y5 Save reason:** a disabled Campaign **Save** says why: pick at least one day, or nothing to save.
- **Y6 Required fields:** Sources marks name and address as required. Errors show next to the field.
- **Y7 Empty screens:** empty Ideas links to Runs; empty Drafts links to Ideas.
- **Y8 Switches:** Features uses switches that apply at once and confirm with **Turned on** or **Turned off**.
- **Y9 Language menu:** a select lists the languages.

## Out of Scope

- API and database changes.
- A server-side MCP address fix; Studio only warns.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Connect AI modal, MCP address warning, short menu, save reason, required fields, empty-screen actions, switches, language menu.
