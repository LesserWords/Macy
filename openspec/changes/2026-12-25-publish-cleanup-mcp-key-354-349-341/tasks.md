# Tasks — #354, #349, #341

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Store a publisher answer that is not live (#354, #353)**
  - **Red:** `tests/test_publishing.py`.
  - **Green:** `engine/services.py`, `engine/integrations/markdown_export.py`, `engine/integrations/fakes.py`.
- [x] **S2. The clean-up merges old copies and keeps facts (#349)**
  - **Red:** `tests/test_issue_349.py`.
  - **Green:** `engine/document_cleanup.py`, `engine/db.py`.
- [x] **S3. The MCP process reads the instance key (#341)**
  - **Red:** `tests/test_pocket_bootstrap.py`.
  - **Green:** `engine/cli.py`.

**Verify:** `sh scripts/check.sh`.
