# Proposal

**Plan Item:** none — issues #307, #309, #311, #313, #325, #331, #338 and #339
**Features:** `F19`
**ADRs:** `ADR-021`, `ADR-037`, `ADR-044`

## Why

A failed load or action in Studio is silent, or looks like an empty workspace. A viewer sees enabled idea decisions. The invite list offers **Revoke** for closed invites. A form can write old values over a preset.

## What Changes

- A failed load shows what did not load and **Try again**. An empty state appears only after a successful load.
- A failed run start, draft open or publish shows its reason. A blocked or failed run shows why.
- Home disables **Approve** and **Skip** for a member who may not decide ideas.
- The invite list holds only open invites (API, CLI and Studio).
- The Connected Apps form follows the saved app.
- An older read or a failed older reload does not undo a newer write. A later reload drops the "did not reload" message.
- Draft Studio gates actions by role, says "saved" only after the server accepts, and protects unsaved image slot text.
- A publish request and a publisher default accept only `draft` or `live`; a stored `scheduled` reads as `draft`.

## Capabilities

### Modified Capabilities
- `admin-ui`: load and action feedback, role gating on Home and Draft Studio, unsaved text, Connected Apps form.
- `publishing`: the publish mode.
- `team-invites`: the invite list.
