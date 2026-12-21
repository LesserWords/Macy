# Proposal

**Plan Item:** none — follow-up of #151, issue #170
**Features:** `F05`, `F22`
**ADRs:** `ADR-031`, `ADR-016`

## Why

A Docker or LAN AI host at `unit_cost_usd = 0` is refused as **Unknown cost** unless an admin sets `free_local`. The first-boot wizard only hinted at this, so a Docker user finished setup with a refused AI and had to find the flag in Connected apps.

## What Changes

- The wizard `local_ollama` step shows **Free on a private (LAN) address**, with the Connected apps warning, unless the address is a known loopback host. An empty address counts as unknown because setup then stores the default `OLLAMA_BASE_URL` as the address, which can be a Docker or LAN host.
- `POST /api/v1/auth/setup` accepts `free_local` (default `false`) and stores it in the `llm` integration settings.

## Out of Scope

- The IP check (`_checked_addresses`) and the bootstrap lock do not change.

## Capabilities

### Modified Capabilities
- `admin-ui`: first-boot Onboarding Wizard.
