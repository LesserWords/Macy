# Proposal

**Plan Item:** `M16-03` — Remove Streamlit (slice 2b of 3)
**Issue:** #28
**Features:** `F19`, `F20`, `F22`
**ADRs:** `ADR-014`, `ADR-036`

## Why

Slice 2 deleted Streamlit. Four things stayed behind:

- Studio does not save the UI language. Streamlit stored it in `users.ui_locale`; Studio forgets it on reload (`F19` parity gap).
- `engine/i18n.py`, the gettext catalogues (`locales/`), `scripts/check_translations.py`, and `babel` had only Streamlit callers. Studio has its own catalogues and parity test.
- The live E2E suite (`tests/test_live_e2e_*.py`) still probes Streamlit (`:8501`, `/_stcore/health`).
- The main `admin-ui` and `operations` specs still describe Streamlit.

## What Changes

- `PUT /api/v1/auth/me/locale` saves the UI language through `services.set_user_ui_locale` (CSRF-checked). `GET /api/v1/auth/me` returns `ui_locale`. Studio applies the saved language after sign-in and saves it when the user switches. Before sign-in, Studio uses the browser language.
- Delete `engine/i18n.py`, `locales/`, `scripts/check_translations.py`, the `check-translations` hook, `babel`, and the image `COPY locales`.
- Live E2E probes Studio `/healthz` on `:8000`.
- Spec deltas replace the Streamlit requirements with Studio ones.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `admin-ui`: Studio language persistence, wizard, and invites; Streamlit-only requirements removed.
- `operations`: Studio service, health route, and secrets in Compose, deploy, and Pocket requirements.

## Impact

`babel` leaves the core dependencies. No schema change. No change to sign-in rules.
