# publishing Delta Specification

## ADDED Requirements

### Requirement: A sitemap import is audited
A sitemap import SHALL emit `settings.changed` with the sitemap host and the result counts. For a local file it SHALL record `local file`, not the path.

#### Scenario: Import recorded
- **WHEN** an admin imports a sitemap
- **THEN** one event holds the host and the counts, and no query part
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_sitemap_import_is_audited`

#### Scenario: Local file imported
- **WHEN** an admin imports a sitemap from a local file
- **THEN** the event holds `local file` and no path
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_sitemap_import_from_a_local_file_is_audited_without_its_path`
