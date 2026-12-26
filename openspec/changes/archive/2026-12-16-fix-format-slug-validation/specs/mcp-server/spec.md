# mcp-server Delta Specification

## ADDED Requirements

### Requirement: Format slug is validated before any read or LLM call
The system SHALL accept only the slug of a known format pack as `format_slug` in `macy_import_draft` and `macy_adapt_draft`. The check SHALL run in the services, before any file read or LLM call, so MCP, CLI and HTTP share it. The pack loader SHALL refuse a pack slug that does not match `[a-z0-9-]+` or that resolves outside the packs directory.

#### Scenario: Unsafe or unknown format slug
- **WHEN** `format_slug` is `../x`, `/etc`, `..\x` or the slug of no format pack
- **THEN** the service raises `ValueError` and MCP returns `INVALID_STATE`, before any file read or LLM call
- **Tests:** `tests/test_format_slug_validation.py::test_import_external_draft_refuses_bad_format_slug`, `tests/test_format_slug_validation.py::test_adapt_draft_for_workspace_refuses_bad_format_slug`, `tests/test_format_slug_validation.py::test_stateless_mcp_tools_refuse_bad_format_slug`

#### Scenario: Pack loader refuses a path outside the packs directory
- **WHEN** a pack slug traverses out of the packs directory or resolves outside it through a symlink
- **THEN** `load_format_pack` raises `PackValidationError` and `compute_pack_version` ignores the slug
- **Tests:** `tests/test_format_slug_validation.py::test_load_format_pack_refuses_path_outside_packs_dir`, `tests/test_format_slug_validation.py::test_load_format_pack_refuses_symlink_resolving_outside_packs_dir`, `tests/test_format_slug_validation.py::test_compute_pack_version_ignores_format_slug_outside_packs_dir`
