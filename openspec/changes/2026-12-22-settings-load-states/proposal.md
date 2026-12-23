# Proposal

**Plan Item:** none — issues #289 and #290
**Features:** `F19`
**ADRs:** `ADR-044`

## Why

A settings panel that did not load shows an empty form. An admin can save it over real data. The Campaign retry also drops keyboard focus, and its alert repeats the top banner.

## What Changes

- The Brand and Connected Apps panels show a form only after their values load.
- Each failed panel names what did not load, and offers **Try again**.
- **Try again** keeps keyboard focus.
- One failed settings request no longer stops the other settings requests.

## Out of Scope

- The Sources, Published posts, Webhooks and Workspace features panels.
- Any API, engine or database change.

## Capabilities

### Modified Capabilities
- `admin-ui`: load states of the settings panels.
