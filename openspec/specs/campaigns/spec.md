# campaigns Specification

## Purpose
Manages campaign configuration, volume, schedule, strategy weights, and spend limits per workspace.

## Requirements

### Requirement: Campaign configuration and validation
The system SHALL allow owners to configure campaigns with locale, market, weekly volume, cron schedule, scoring weights, and spend caps.

#### Scenario: Valid campaign settings saved with audit event
- **WHEN** valid campaign settings are saved
- **THEN** campaign is updated and a settings.changed event is written with before and after values

#### Scenario: Invalid spend cap rejected
- **WHEN** a spend cap is missing, non-positive, or run cap exceeds monthly cap
- **THEN** saving is rejected with a validation error

#### Scenario: Scoring weights must sum to 100
- **WHEN** campaign scoring weights are edited
- **THEN** they must sum to 100 or saving is rejected

### Requirement: Active plugin locale support check
The system SHALL verify that every active plugin configured for the workspace supports the chosen campaign locale before saving campaign settings, and SHALL reject unsupported locales with an `UnsupportedLocale` error naming the offending plugin.

#### Scenario: Unsupported locale rejected naming plugin
- **WHEN** an owner attempts to save a campaign locale that is not supported by an active plugin
- **THEN** saving fails with an `UnsupportedLocale` error whose message includes the plugin name

### Requirement: Campaign run snapshot isolation
The system SHALL ensure that updating campaign settings takes effect on subsequent runs while any run already in progress retains its snapshotted settings.

#### Scenario: In-progress run unaffected by campaign update
- **WHEN** campaign settings (such as `run_cap_usd` or `articles_per_week`) are updated while a run is already in progress
- **THEN** the in-progress run retains its original `run_cap_usd` snapshot and the next created run uses the newly saved values

### Requirement: Pre-save monthly cost estimation
The system SHALL calculate and display the estimated monthly cost (`articles_per_week * per_article_estimate + fixed_research`) on the Campaign Settings screen and update it dynamically when the weekly volume changes prior to saving.

#### Scenario: Changing weekly volume updates estimated monthly cost before save
- **WHEN** the owner changes the `articles_per_week` volume on the Campaign Settings screen
- **THEN** the displayed estimated monthly cost updates immediately before the campaign is saved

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
