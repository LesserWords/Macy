# Design

## Decisions

1. **Delete, do not deprecate.** No stack runs Streamlit after slice 1, so nothing calls the code.
2. **Keep gettext catalogs.** CLI messages and `scripts/check_translations.py` still use `locales/`.
3. **One login rate-limit store.** `engine/passwords.py` keeps the only store; `services.login` uses it. The Streamlit copy goes with `engine/auth.py` (exit review S3).
4. **Journeys run Studio with uvicorn**, as `J-STUDIO` does: `J-POCKET` walks the Onboarding Wizard on an empty database; `J-TEAM` creates an invite in Workspace Settings, redeems it on the join page, and approves an idea as the editor.

## Risks

- **Old Google redirect URI** stays allowed in the Google client until the owner removes it. No route serves it, so it cannot complete a sign-in.
