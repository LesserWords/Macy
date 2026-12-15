# publishing Delta Specification

## ADDED Requirements

### Requirement: Exports carry image slots and use only delivered assets
`markdown_export` SHALL replace each image marker with `![alt_text](asset_url)` when the slot has an asset, and with an HTML comment placeholder holding the slot ID, purpose and prompt when it has none. The `http_webhook` payload SHALL include `image_slots`. JSON-LD `Article.image` SHALL be set only from a delivered `hero` asset and SHALL be absent otherwise (`M18-06`, `ADR-048`).

#### Scenario: Export before and after delivery
- **WHEN** an approved draft with one `hero` and one `inline` slot is exported, then the `hero` gets `https://cdn.example.com/h.webp` and is exported again
- **THEN** the first export has two placeholders and no JSON-LD `image`; the second has the `hero` image in JSON-LD and one placeholder left
- **Tests:** `tests/test_m18_06_image_export.py::test_placeholders_then_delivered_hero`

### Requirement: Image slot values are safe in every export
Slot IDs SHALL match `^[a-z0-9-]{1,32}$`. In a placeholder comment, `--` and `>` in the prompt SHALL be neutralised. Alt text SHALL be escaped for Markdown (`[`, `]`, `\`, line breaks). `asset_url` SHALL be `https`, SHALL pass `validate_safe_url(url, is_production=True)`, and SHALL be written percent-encoded so `(`, `)` and spaces cannot end the Markdown link (`M18-06`, `ADR-048`).

#### Scenario: Injection attempts stay inert
- **WHEN** a slot prompt contains `--><script>x</script>`, its alt text contains `](javascript:x)`, and its asset URL contains `)` and a space
- **THEN** the export has no closed comment, no extra link and no raw `<script>`, and the image link points to the encoded URL
- **Tests:** `tests/test_m18_06_image_export.py::test_export_neutralises_injection`

#### Scenario: Non-https or private asset refused
- **WHEN** an editor sets `asset_url` to `http://cdn.example.com/h.webp` or to `https://10.0.0.5/h.webp`
- **THEN** the API returns a validation error and the slot is unchanged
- **Tests:** `tests/test_m18_06_image_api.py::test_asset_url_requires_public_https`
