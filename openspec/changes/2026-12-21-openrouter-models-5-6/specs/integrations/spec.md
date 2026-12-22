# integrations Delta Specification

## ADDED Requirements

### Requirement: OpenRouter default stage models
The `openrouter` plugin SHALL default `research` and `score` to `anthropic/claude-haiku-5.5`, and `brief`, `write` and `evaluate` to `anthropic/claude-opus-5.6` (`ADR-007`).

#### Scenario: Settings without a model choice
- **WHEN** `openrouter` settings give no `models_by_stage`
- **THEN** each stage takes its default model
- **Slice:** S1
- **Tests:** `tests/test_integrations.py::test_openrouter_default_stage_models`
