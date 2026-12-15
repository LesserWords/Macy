# quality Delta Specification

## ADDED Requirements

### Requirement: Editorial review stage before Gate 2
The system SHALL run an isolated LLM `review` stage on each draft that passes `evaluate`, before Gate 2.
- It SHALL use `prompts/review.md`.
- It SHALL record `usage_ledger` rows with `stage = 'review'`.
- It SHALL persist one `review_reports` row per draft revision.
- It SHALL route findings through the existing revision routing, under the shared 2-revision cap (`ADR-002`, `ADR-016`).

#### Scenario: Invented experience is sent back to the writer
- **WHEN** a draft passes `evaluate` but contains a customer quote that no source or brief input supports
- **THEN** the review returns `REVISION` with a critical `invented_experience` finding quoting the span
- **AND** the next draft revision is created through the `write` route
- **Tests:** `tests/test_m18_02_review.py::test_invented_experience_is_sent_back_to_the_writer`

#### Scenario: Clean draft reaches Gate 2 with its review report
- **WHEN** the review returns `PASS`
- **THEN** a `review_reports` row with verdict `pass` is stored and `draft.awaiting_approval` is emitted
- **AND** the draft detail shows the reviewer's human-input notes
- **Tests:** `tests/test_m18_02_review.py::test_clean_draft_reaches_gate_2_with_its_review_report`, `web/src/__tests__/DraftStudio.test.tsx`

#### Scenario: Review shares the revision cap
- **WHEN** a draft at `revision = 2` still has review findings
- **THEN** no `revision = 3` is created and the draft reaches Gate 2 with the findings shown
- **Tests:** `tests/test_m18_02_review.py::test_review_shares_the_revision_cap`, `tests/test_m18_02_review.py::test_review_reject_returns_the_topic_to_the_pool`

#### Scenario: SERP digest is skipped without a search plugin
- **WHEN** the workspace has no `news_search` plugin with web results
- **THEN** the review runs without `serp_gap` and `generic_section`
- **AND** the report records that the SERP digest was skipped
- **Tests:** `tests/test_m18_02_review.py::test_serp_digest_is_skipped_without_a_search_plugin`, `tests/test_m18_02_review.py::test_failed_serp_search_does_not_block_the_review`

#### Scenario: SERP digest uses the top results and a 7-day cache
- **WHEN** the workspace has a `news_search` plugin
- **THEN** the digest holds the top 3 results, and a second review of the same keyword within 7 days does not search again
- **Tests:** `tests/test_m18_02_review.py::test_serp_digest_uses_top_three_results_and_the_cache`

### Requirement: Deterministic batch sameness check
The system SHALL compare each draft with the latest draft of the last 10 other opportunities in the same workspace, using shape and text-similarity signals, without an LLM call. It SHALL report `structure_repeat` when the draft exceeds the sameness thresholds.

#### Scenario: Repeated shape is reported
- **WHEN** a draft has the same H2 count, FAQ count and CTA text as at least 3 of the last 5 drafts
- **THEN** the sameness report contains a `structure_repeat` finding routed to `brief`
- **Tests:** `tests/test_m18_02_sameness.py::test_identical_shape_against_three_of_last_five_is_reported`, `tests/test_m18_02_sameness.py::test_similar_opening_and_headings_are_reported`, `tests/test_m18_02_sameness.py::test_similar_closing_is_reported`

#### Scenario: Varied drafts pass
- **WHEN** a draft differs in shape and its opening, headings and closing are under the thresholds
- **THEN** the sameness report has no findings
- **Tests:** `tests/test_m18_02_sameness.py::test_varied_drafts_pass`, `tests/test_m18_02_sameness.py::test_no_recent_drafts_means_no_findings`, `tests/test_m18_02_sameness.py::test_trigram_similarity_bounds`

#### Scenario: Other workspaces are never read
- **WHEN** the sameness check runs for workspace A
- **THEN** it reads only drafts of workspace A
- **Tests:** `tests/test_tenant_scoping.py::test_multi_tenant_brief_and_evidence_isolation`
