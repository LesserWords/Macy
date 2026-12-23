# Tasks — import, ingest and key rotation bug fixes

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. An ingest keeps stored documents (#295)**
  - **Red:** `tests/test_issues_295_299.py -k ingest_keeps or ingest_canonical`.
  - **Green:** `engine/services.py`; `engine/db.py`; `engine/mcp/mock_store.py`.

- [x] **S2. Ad-hoc runs stay out of the way of the weekly run (#297)**
  - **Red:** `tests/test_issues_295_299.py -k rerun or gate1 or rejected_import or weekly_run`.
  - **Green:** `engine/services.py`; `engine/db.py`; `engine/quality/evaluate.py`.

- [x] **S3. Audit events and role texts (#298)**
  - **Red:** `tests/test_issues_295_299.py -k event or atomic or role`.
  - **Green:** `engine/services.py`; `engine/production/writer.py`; `engine/mcp/tools_*.py`.

- [x] **S4. Key rotation reports skipped secrets (#299)**
  - **Red:** `tests/test_issues_295_299.py -k rotate`.
  - **Green:** `engine/integrations/config.py`; `engine/cli.py`; `docs/runbook.md`.

- [x] **S5. Scoring never picks a stopped run by itself (#297)**
  - **Red:** `tests/test_issues_295_299.py -k scoring`.
  - **Green:** `engine/services.py`; `engine/mcp/mock_store.py`; `engine/mcp/tools_research.py`.

- [x] **S6. Results name what a call did not use (#295)**
  - **Red:** `tests/test_issues_295_299.py -k ingest_names or ingest_checks or ingest_writes or reused_document or mock_store`.
  - **Green:** `engine/services.py`; `engine/db.py`; `engine/mcp/mock_store.py`; `engine/mcp/tools_*.py`.

- [x] **S7. Ad-hoc runs use the active campaign (#319), webhook role texts (#298)**
  - **Red:** `tests/test_issues_295_299.py -k active_campaign`; `tests/test_webhooks.py -k permissions`.
  - **Green:** `engine/services.py`.

- **Verify:** `uv run pytest tests/test_issues_295_299.py`; `sh scripts/check.sh`.
