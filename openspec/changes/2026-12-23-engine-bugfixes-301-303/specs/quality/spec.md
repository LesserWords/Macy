## ADDED Requirements

### Requirement: The banned-phrase check reads image alt text
The banned-phrase check SHALL read the `alt_text` of each image slot. It SHALL NOT read the image `prompt`, which is not published (`F14`).

#### Scenario: Banned phrase in alt text
- **WHEN** a draft's only banned phrase is in an image's alt text
- **THEN** the check fails and names the image slot
- **Slice:** S2
- **Tests:** `tests/test_issue_302_alt_text.py::test_a_banned_phrase_in_alt_text_fails_the_check`, `tests/test_issue_302_alt_text.py::test_an_image_prompt_is_not_checked`

#### Scenario: Only the alt text has a banned phrase
- **WHEN** a banned phrase in image alt text is the only critical failure
- **THEN** the draft goes to the person with the finding, and no rewrite runs
- **Slice:** S2
- **Tests:** `tests/test_review2_301_303.py::test_a_banned_phrase_in_alt_text_goes_to_the_person_without_a_rewrite`
