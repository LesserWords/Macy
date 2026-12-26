# Tasks — #301, #302, #303, #317

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Unknown or invalid format pack is an error (#301)**
  - **Red:** `tests/test_issue_301_format_slug.py`, `tests/test_review_pack_version_and_format.py`.
  - **Green:** `engine/strategy/brief.py`, `engine/production/writer.py`, `engine/services.py`, `engine/config.py`.
- [x] **S2. Alt text is checked (#302)**
  - **Red:** `tests/test_issue_302_alt_text.py`.
  - **Green:** `engine/quality/checks.py`.
- [x] **S3. Runs record the pack version (#303)**
  - **Red:** `tests/test_issue_303_pack_version.py`, `tests/test_review_pack_version_and_format.py`.
  - **Green:** `engine/config.py`, `engine/scheduler.py`, `engine/services.py`.
- [x] **S4. A source switch keeps a concurrent edit (#317)**
  - **Red:** `tests/test_issue_317_source_switch.py`.
  - **Green:** `engine/services.py`.

The review tests of S1 to S3 are in `tests/test_review2_301_303.py`.

**Verify:** `sh scripts/check.sh`.
