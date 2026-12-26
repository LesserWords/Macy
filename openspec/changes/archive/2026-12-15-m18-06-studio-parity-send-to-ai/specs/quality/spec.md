# quality Delta Specification

## ADDED Requirements

### Requirement: Findings carry an optional quote
`Finding` SHALL accept an optional `quote` with the exact draft text the finding is about. The reviewer and the evaluator SHALL fill it when a finding is about one passage. When `quote` is empty, consumers SHALL read a leading `"…"` span from `detail` (`M18-06`, `ADR-048`).

#### Scenario: Reviewer finding exposes its quote
- **WHEN** the fake reviewer returns `invented_experience` about the sentence "Our customers love it"
- **THEN** the stored finding has `quote = "Our customers love it"` and `GET /drafts/{id}` returns it with severity and route
- **Tests:** `tests/test_m18_06_review_findings_api.py::test_review_findings_with_quote`

### Requirement: Deterministic image-slot checks
`engine/quality/checks.py` SHALL check image slots without an LLM call: `image_alt_text`, `image_slot_count` (format pack limits and `require_hero`), `image_anchor` (marker and slot 1:1, unique IDs) and `image_aspect_ratio`. These checks SHALL NOT be critical. The evaluator and the reviewer SHALL receive the slots in their input (`M18-06`, `ADR-048`).

#### Scenario: Missing alt text and an orphan marker
- **WHEN** a draft has a slot with empty `alt_text` and a marker with no slot
- **THEN** the quality report has `image_alt_text` and `image_anchor` findings, and the verdict is not `REJECT` because of them
- **Tests:** `tests/test_m18_06_image_checks.py::test_alt_text_and_orphan_marker`
