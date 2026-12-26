# Tasks — draft front matter

## Vertical Slices (`Red → Green → Refactor`)

- [x] **S1. Front matter holds plain values**
  - **Red:** `tests/test_draft_front_matter.py`; `tests/test_brand_yaml_rules.py`; `tests/test_research.py`; `tests/test_quality_checks.py`; `tests/test_mcp_research_gate1.py`; `tests/test_m18_06_ai_actions_integrated.py`.
  - **Green:** `engine/plain_yaml.py`; `engine/contracts.py`; `engine/api/routes_editorial.py`; `engine/production/writer.py`; `engine/services.py`; `engine/api/routes_admin.py`; `engine/research.py`.
  - **Verify:** `uv run pytest tests/test_draft_front_matter.py tests/test_brand_yaml_rules.py tests/test_research.py tests/test_writer.py tests/test_m18_06_import.py`.
