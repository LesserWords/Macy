# Design

## Language persistence

- API: `PUT /api/v1/auth/me/locale` `{ui_locale}` → `services.set_user_ui_locale(user_id=…)`. Unsupported value → `400`. Same CSRF rule as other writes. The service already validates and audits.
- Studio: after `/auth/me`, call `i18n.changeLanguage(me.user.ui_locale)`. The language toggle changes the language and sends the `PUT`. A failed save keeps the new language for this page only.
- Before sign-in: browser language (`pt*` → `pt-BR`, otherwise `en-US`).

## Removal

`engine/i18n.py` has no caller in `engine/` after slice 2. Studio catalogues (`web/src/locales/*.json`) and `web/src/__tests__/i18n.test.ts` replace the gettext gate; `Intl` formats dates and money in the browser.

## Risks

- Existing users keep `pt-BR` (column default) until they switch once. Acceptable: same as Streamlit first sign-in without `Accept-Language`.
