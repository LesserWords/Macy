# admin-ui Delta Specification

## MODIFIED Requirements

### Requirement: Studio Trusted Sources settings
Studio SHALL let an admin list trusted sources, switch each on or off, add a source, and edit a source of the own workspace through admin-tier services, and SHALL refuse a duplicate domain or invalid values with `400` (`F04`, `ADR-014`).

#### Scenario: Admin adds, edits, and switches off a source
- **WHEN** an admin adds a source, edits its name, and switches it off in Workspace Settings
- **THEN** the sources list shows the new name as off; adding the same domain again is refused with `400`
- **Slice:** S2
- **Tests:** `tests/test_m16_01_sources_api.py::test_admin_adds_edits_and_toggles_sources`, `tests/test_m16_01_admin_api.py::test_admin_routes_refuse_editor_and_viewer`, `web/src/__tests__/SourcesSettings.test.tsx`

## ADDED Requirements

### Requirement: The Sources screen shows shared sources as not editable
The Sources screen SHALL show a shared source without an edit control. It SHALL keep the on/off switch and SHALL show a short reason in the language of the user.

#### Scenario: Shared source listed
- **WHEN** an admin opens Trusted Sources and the list holds a shared source
- **THEN** the source has a switch and a visible reason, and no **Edit** button
- **Slice:** S2
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_brand_fields_and_check_all` (unit half: `web/src/__tests__/SourcesSettings.test.tsx`)
