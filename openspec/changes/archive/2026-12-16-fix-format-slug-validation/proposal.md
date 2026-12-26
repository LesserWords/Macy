# Proposal

**Plan Item:** none — security follow-up tracked in #169
**Features:** `F21`
**ADRs:** `ADR-043`

## Why

`format_slug` of `macy_import_draft` and `macy_adapt_draft` is a free string. It reaches `config._resolve_pack_dir`, which joins it to the packs directory without a check. A slug such as `../x` or an absolute path makes `load_format_pack` parse `format.yaml` and `rubric.yaml` from a directory outside the packs directory.

## What Changes

- `import_external_draft`, `adapt_draft_for_workspace`, `check_draft_stateless` and `adapt_draft_stateless` call `config.require_format_slug` before any file read or LLM call. An unknown slug raises `ValueError`; MCP returns `INVALID_STATE`.
- `config._resolve_pack_dir` and `compute_pack_version` accept only slugs that match `[a-z0-9-]+` and resolve inside the packs directory.

## Out of Scope

- Brief services (`generate_brief`, `get_or_create_mcp_brief`) keep their `format_slug` handling.

## Capabilities

### Modified Capabilities
- `mcp-server`: format slug validation.
