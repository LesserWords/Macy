# admin-ui Delta Specification

## ADDED Requirements

### Requirement: The Sources screen shows shared sources as not editable
The Sources screen SHALL show a shared source without an edit control. It SHALL keep the on/off switch and SHALL show a short reason in the language of the user.

#### Scenario: Shared source listed
- **WHEN** an admin opens Trusted Sources and the list holds a shared source
- **THEN** the source has a switch and a visible reason, and no **Edit** button
- **Slice:** S2
- **Tests:** `tests/e2e/test_marketing_studio_e2e.py::test_j_studio_m18_06_brand_fields_and_check_all` (unit half: `web/src/__tests__/SourcesSettings.test.tsx`)
