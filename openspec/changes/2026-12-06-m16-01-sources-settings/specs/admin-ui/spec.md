# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio Trusted Sources settings
Studio SHALL let an admin list trusted sources, switch each on or off, and add or edit a source through admin-tier services, and SHALL refuse a duplicate domain or invalid values with `400` (`F04`, `ADR-014`).

#### Scenario: Admin adds, edits, and switches off a source
- **WHEN** an admin adds a source, edits its name, and switches it off in Workspace Settings
- **THEN** the sources list shows the new name as off; adding the same domain again is refused with `400`
- **Tests:** `tests/test_m16_01_sources_api.py::test_admin_adds_edits_and_toggles_sources`, `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`, `web/src/__tests__/SourcesSettings.test.tsx`
