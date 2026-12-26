# tooling Delta Specification

## ADDED Requirements

### Requirement: MODIFIED requirement headers exist in the main spec
The system SHALL fail `check_traceability.py` when an open OpenSpec change has a `MODIFIED` requirement header that `openspec/specs/<capability>/spec.md` does not have, and SHALL name the change and the header. Archived changes SHALL be skipped.

#### Scenario: MODIFIED header missing from the main spec
- **WHEN** an open change modifies `### Requirement: Ghost` and the main spec has no such header
- **THEN** `check_traceability.py` fails and names the change and `Ghost`; an archived change with the same delta passes
- **Slice:** S1
- **Tests:** `tests/test_h2_05_traceability.py::test_modified_header_check_finds_missing_headers`, `tests/test_h2_05_traceability.py::test_repo_modified_headers_exist_in_main_specs`

### Requirement: Relative Markdown links resolve
The system SHALL fail `check_traceability.py` when a tracked `.md` file has a relative link whose target file does not exist, and SHALL name the file, the line and the target. URLs, anchors, absolute paths, code spans and fenced code SHALL be skipped.

#### Scenario: Broken relative link
- **WHEN** `docs/a.md` line 3 links `missing.md` and no such file exists next to it
- **THEN** `check_traceability.py` fails with `docs/a.md:3: missing.md`; links to existing files, URLs, anchors and links inside code pass
- **Slice:** S2
- **Tests:** `tests/test_h2_05_traceability.py::test_link_check_finds_broken_relative_links`, `tests/test_h2_05_traceability.py::test_repo_relative_links_resolve`
