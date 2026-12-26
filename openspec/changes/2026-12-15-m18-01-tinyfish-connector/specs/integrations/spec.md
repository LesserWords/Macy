# integrations Delta Specification

## ADDED Requirements

### Requirement: Pro Cloud preset uses TinyFish search
The `pro_cloud` preset SHALL bind `news_search` to `tinyfish`. `brave` SHALL remain registered and selectable per workspace (`ADR-031`).

#### Scenario: Applying pro_cloud binds tinyfish
- **WHEN** a workspace owner applies the `pro_cloud` preset
- **THEN** `news_search` is persisted as `tinyfish`
- **AND** `brave` is still listed among `news_search` plugins in Connected Apps
- **Tests:** `tests/test_tinyfish.py::test_pro_cloud_preset_binds_tinyfish`
