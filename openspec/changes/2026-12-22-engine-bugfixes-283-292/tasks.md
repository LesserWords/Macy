# Tasks — #283, #287, #288, #291, #292

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Run sources of the workspace's pack only (#291)**
  - **Red:** `tests/test_issue_291_run_sources.py`.
  - **Green:** `engine/research.py`.
- [x] **S2. One-key capability write (#283)**
  - **Red:** `tests/test_issue_283_config_keys.py`.
  - **Green:** `engine/db.py`, `engine/services.py`.
- [x] **S3. Read the stored row inside the write transaction (#287)**
  - **Red:** `tests/test_issue_287_locked_before.py`.
  - **Green:** `engine/db.py`, `engine/services.py`.
- [x] **S4. Tell the previous parent about a re-point (#288)**
  - **Red:** `tests/test_issue_288_repoint_event.py`.
  - **Green:** `engine/services.py`.
- [x] **S5. Name of a shared source in scoring (#292)**
  - **Red:** `tests/test_issue_292_shared_source_name.py`.
  - **Green:** `engine/strategy/score.py`.

**Verify:** `sh scripts/check.sh`.
