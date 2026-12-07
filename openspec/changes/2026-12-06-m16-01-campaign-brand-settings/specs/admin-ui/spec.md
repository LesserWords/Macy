# admin-ui Delta Specification

## ADDED Requirements

### Requirement: Studio campaign settings use a friendly schedule and strategy presets
Studio SHALL let an admin set the campaign schedule by weekdays and time instead of a cron string, SHALL offer strategy presets whose scoring weights sum to `100`, and SHALL rely on the service to reject an invalid cron line or weight set (`F02`, `F03`, `ADR-014`).

#### Scenario: Every Monday at 9:00 AM becomes a valid cron line
- **WHEN** an admin picks Monday and 09:00 and the **Growth / SEO** preset, then saves
- **THEN** the campaign stores `0 9 * * 1` and the preset weights; a weight set that does not sum to `100` or an invalid cron line is refused with `400`
- **Tests:** `tests/test_m16_01_campaign_brand_api.py::test_campaign_saves_friendly_schedule_and_strategy_weights`, `web/src/__tests__/CampaignBrandSettings.test.tsx`

### Requirement: Studio Brand Voice settings with banned-word chips and YAML
Studio SHALL let an admin edit voice and positioning, manage banned words as chips, and import or export the brand profile as `.yaml` under **Advanced** (`F03`, `ADR-014`).

#### Scenario: Chips save and YAML round-trips
- **WHEN** an admin adds or removes banned-word chips and saves, or exports, edits, and imports the YAML
- **THEN** the current brand profile shows the change; a blank voice is refused with `400`
- **Tests:** `tests/test_m16_01_campaign_brand_api.py::test_brand_voice_chips_and_yaml_roundtrip`, `web/src/__tests__/CampaignBrandSettings.test.tsx`
