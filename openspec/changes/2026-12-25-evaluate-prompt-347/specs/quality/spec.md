# quality Delta Specification

## ADDED Requirements

### Requirement: The judge knows where the evidence text came from
The evaluate prompt SHALL say what each `fetch_status` means: `ok` is stored page text or a search snippet, `not_fetched` is text that a caller supplied and Macy did not check, and any other value is a page that Macy could not read. It SHALL NOT call the evidence verified. It SHALL tell the judge not to lower the score or the verdict only for `not_fetched`.

#### Scenario: Ingested evidence
- **WHEN** a draft rests on ingested sources
- **THEN** the judge reads their status in the prompt and judges the draft against the supplied text
- **Slice:** S1
- **Tests:** `tests/test_evaluator.py::test_evaluate_prompt_says_which_evidence_macy_checked`
