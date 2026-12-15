# publishing Delta Specification

## ADDED Requirements

### Requirement: Exports carry image slots and use only delivered assets
`markdown_export` SHALL replace each image marker with `![alt_text](asset_url)` when the slot has an asset, and with an HTML comment placeholder holding the slot ID, purpose and prompt when it has none. The `http_webhook` payload SHALL include `image_slots`. JSON-LD `Article.image` SHALL be set only from a delivered `hero` asset and SHALL be absent otherwise. Setting `asset_url` SHALL accept `https` URLs only and SHALL NOT change draft status or Gate 2 state (`M18-06`, `ADR-048`).

#### Scenario: Export before and after delivery
- **WHEN** an approved draft with one `hero` and one `inline` slot is exported, then the `hero` gets `https://cdn.example.com/h.webp` and is exported again
- **THEN** the first export has two placeholders and no JSON-LD `image`; the second has the `hero` image in JSON-LD and one placeholder left
- **Tests:** `tests/test_m18_06_image_export.py::test_placeholders_then_delivered_hero`

#### Scenario: Non-https asset refused
- **WHEN** an editor sets `asset_url` to `http://cdn.example.com/h.webp`
- **THEN** the API returns a validation error and the slot is unchanged
- **Tests:** `tests/test_m18_06_image_api.py::test_asset_url_requires_https`
