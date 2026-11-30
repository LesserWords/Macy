# campaigns Delta Specification

## ADDED Requirements

### Requirement: Configurable candidate theme pool and default research depth
The system SHALL allow campaign configuration in `campaigns.config` JSONB to specify `candidate_themes_count` (`5..30`, default `10`), `research_depth` (`shallow`, `standard`, or `deep`, default `standard`), `auto_widen_window` (`bool`, default `True`), and optional `max_per_source` (`1..30`, default `None`) with full backward compatibility for existing campaign rows lacking those keys.

#### Scenario: Legacy campaign config without theme pool or depth keys loads default values
- **WHEN** an existing campaign JSONB config omitting `candidate_themes_count`, `research_depth`, `auto_widen_window`, and `max_per_source` is validated
- **THEN** `CampaignConfig` defaults deterministically to `candidate_themes_count=10`, `research_depth="standard"`, `auto_widen_window=True`, and `max_per_source=None` without error

#### Scenario: Out-of-range candidate theme pool count is rejected
- **WHEN** a user submits `candidate_themes_count` below `5` (such as `4`) or above `30` (such as `31`), or an unknown `research_depth` value
- **THEN** validation fails cleanly and refuses to persist the invalid campaign configuration

#### Scenario: Per-run overrides snapshot without mutating saved campaign defaults
- **WHEN** a weekly run is launched with explicit overrides (`candidate_themes_count=20`, `research_depth="shallow"`) on a campaign configured for `10` / `"standard"`
- **THEN** the run records the effective `20` / `"shallow"` snapshot in its run metadata while the saved campaign configuration remains `10` / `"standard"`

### Requirement: Depth- and breadth-aware monthly cost estimation and high-spend warning
The system SHALL compute dynamic estimated monthly spend as a monotonic function of `articles_per_week`, `candidate_themes_count`, and `research_depth`, and display an explicit spend warning banner in the Admin UI whenever `candidate_themes_count >= 20` and `research_depth == "deep"`.

#### Scenario: Changing theme pool count or research depth updates estimated monthly cost monotonically
- **WHEN** the campaign owner increases `candidate_themes_count` from `5` to `30` or upgrades `research_depth` from `shallow` through `standard` to `deep`
- **THEN** the calculated monthly cost estimate increases strictly across profiles (`shallow < standard < deep`) before saving

#### Scenario: High-volume deep discovery displays a pre-save cost warning
- **WHEN** the owner selects `candidate_themes_count >= 20` alongside `research_depth == "deep"` on Campaign Settings
- **THEN** the UI displays a clear warning callout explaining the higher discovery API spend and recommending `shallow` discovery with per-theme `deep` briefing as a cost-saving alternative
