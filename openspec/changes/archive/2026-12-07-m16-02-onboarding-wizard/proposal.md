# Proposal

**Plan Item:** `M16-02` — Studio first-boot Onboarding Wizard
**Issue:** #28
**Features:** `F19`, `F22`
**ADRs:** `ADR-029`, `ADR-031`, `ADR-036`

## Why

The Streamlit Pocket Setup Wizard is the only first-boot path in a browser. `M16-03` removes Streamlit.

## What Changes

- **API:** `GET /api/v1/auth/setup` reports whether setup is needed (zero workspaces) with the presets and capabilities; `POST /api/v1/auth/setup` calls `services.bootstrap_onboarding` (password required), auto-seeds from the website when given (a seed failure keeps the setup and returns `seed_error`), and opens a session for the new admin. After setup, `POST` returns `403`.
- **Wizard:** three steps — Account (email, password, workspace name), Features & apps (capabilities, stack preset, optional Ollama address or AI API key), Website (optional). Studio shows it instead of sign-in while setup is needed. `pt-BR` and `en-US`.
- **Service:** `bootstrap_onboarding` takes a transaction advisory lock, so two first-boot requests at the same time cannot both create a first workspace.

## Out of Scope

- Industry pack choice: the default pack applies, as in `macy init --non-interactive`.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio Onboarding Wizard.
