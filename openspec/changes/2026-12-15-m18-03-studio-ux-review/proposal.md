# Proposal

**Plan Item:** `M18-03` — Studio UX review fixes (red and green findings)
**Issue:** #117
**Features:** `F19`, `F22`
**ADRs:** `ADR-036`, `ADR-044`

## Why

The owner ran a UX review of Studio on 2026-12-15. It found four blocking problems:

- Changes disappear without a warning.
- Home invites a run with no setup and no cost.
- App status contradicts itself.
- A reload always returns to Home.

It also found small consistency faults.

## What Changes

- **R1 Unsaved changes:** the Campaign form keeps its draft when you change tab and shows **Unsaved changes**.
- **R2 Readiness checklist:** Home shows sources → brand voice → apps → run, each with its state and a link. The run button shows the per-run cap (**Limit: US$ 5 per run**).
- **R3 App status:** the Settings tile says **1 of 6 verified**. Each app shows a colour and an icon for its state, and the time of its last test. **Test all** tests every app.
- **R4 One URL per screen:** each screen and settings panel has its own path (`/ideias`, `/configuracoes/fontes`). A reload keeps the screen. `engine/api` serves `index.html` for unknown non-API paths.
- **G1 Primary button:** every primary action uses `btn btn-primary`.
- **G2 Layout:** every screen uses one width and one title size.
- **G3 Words:** translate plugin field titles and options (`Api Key`, `Default Model`, `Data Policy`, `deny`). Replace `Gate 1` and `RBAC` with plain words.
- **G4 Cursor:** enabled buttons show the pointer cursor.
- **G5 Language:** `<html lang>` follows the UI language.

## Out of Scope

- Yellow findings (Connect AI as a modal, MCP URL check, shorter nav labels, disabled-save reason, required fields, empty-state actions, switches, language menu). They go to a follow-up change.
- API or database changes, except the SPA fallback route.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: unsaved-change warning, readiness checklist, app status, one path per screen, consistency fixes.
