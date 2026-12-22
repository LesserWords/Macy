# publishing Delta Specification

## ADDED Requirements

### Requirement: A sitemap import is audited
A sitemap import SHALL emit `settings.changed` with the sitemap host and the result counts.

#### Scenario: Import recorded
- **WHEN** an admin imports a sitemap
- **THEN** one event holds the host and the counts, and no query part
- **Slice:** S1
- **Tests:** `tests/test_issues_276_278.py::test_sitemap_import_is_audited`
