# Proposal

**Plan Item:** none — issues #307, #309, #311 and #313
**Features:** `F19`
**ADRs:** `ADR-037`, `ADR-044`

## Why

A failed load or action in Studio is silent, or looks like an empty workspace. A viewer sees enabled idea decisions. The invite list offers **Revoke** for closed invites. A form can write old values over a preset.

## What Changes

- A failed load shows what did not load and **Try again**. An empty state appears only after a successful load.
- A failed run start, draft open or publish shows its reason. A blocked or failed run shows why.
- Home disables **Approve** and **Skip** for a member who may not decide ideas.
- The invite list holds only open invites (API, CLI and Studio).
- The Connected Apps form follows the saved app.
- An older read or a failed older reload does not undo a newer write. A later reload drops the "did not reload" message.

## Out of Scope

- The Draft Studio half of #309: **Edit text**, **Save**, **Publish** and the "saved" message. It follows the draft safety change.

## Capabilities

### Modified Capabilities
- `admin-ui`: load and action feedback, role gating on Home, Connected Apps form.
- `team-invites`: the invite list.
