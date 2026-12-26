# Tasks — #329

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Each surface names its repair**
  - **Red:** `tests/test_issue_329.py`.
  - **Green:** `engine/config.py`, `engine/cli.py`, `engine/mcp/errors.py`, `engine/api/errors.py`.
- [x] **S2. Studio regenerates with a chosen format**
  - **Red:** `tests/test_issue_329.py`, `web/src/__tests__/BriefPanel.test.tsx`, `tests/e2e/test_marketing_studio_e2e.py`.
  - **Green:** `engine/services.py`, `engine/strategy/brief.py`, `engine/api/routes_editorial.py`, `web/src/components/BriefPanel.tsx`, `web/src/locales/`.
