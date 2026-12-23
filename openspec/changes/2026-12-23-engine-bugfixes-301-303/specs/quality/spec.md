## ADDED Requirements

### Requirement: The banned-phrase check reads image alt text
The banned-phrase check SHALL read the `alt_text` of each image slot. It SHALL NOT read the image `prompt`, which is not published (`F13`).

#### Scenario: Banned phrase in alt text
- **WHEN** a draft's only banned phrase is in an image's alt text
- **THEN** the check fails and names the image slot
- **Slice:** S2
- **Tests:** `tests/test_issue_302_alt_text.py::test_a_banned_phrase_in_alt_text_fails_the_check`, `tests/test_issue_302_alt_text.py::test_an_image_prompt_is_not_checked`
