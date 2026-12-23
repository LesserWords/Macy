# writing Delta Specification

## ADDED Requirements

### Requirement: One adaptation is one run
An adaptation SHALL keep its cost, brief, idea and draft on one run. It SHALL check every source address before any spend.

#### Scenario: Adapt a draft
- **WHEN** a member adapts a draft
- **THEN** one run holds the cost, the idea and the draft
- **Slice:** S2
- **Tests:** `tests/test_m11_03_adapt_surfaces.py::test_one_adaptation_one_run`

#### Scenario: Source without an address
- **WHEN** a source has no address
- **THEN** it is stored once
- **Slice:** S2
- **Tests:** `tests/test_m11_03_adapt_surfaces.py::test_urlless_source_stored_once`

#### Scenario: Refused address
- **WHEN** a source address is private
- **THEN** the call is refused with no run and no spend
- **Slice:** S2
- **Tests:** `tests/test_issue_330.py::test_adapt_checks_urls_before_spend`
