# mcp-server Delta Specification

## ADDED Requirements

### Requirement: A research ingest keeps stored documents
A research ingest SHALL look up each document by its canonical address. When the workspace has a document with that address, the ingest SHALL link the research record to it, leave the document unchanged, and name it in `reused_document_ids`.

#### Scenario: The address is already stored
- **WHEN** a member ingests an address that a run already stored
- **THEN** the document keeps its title, text, statuses and `meta`, and the result names it as reused
- **Slice:** S1
- **Tests:** `tests/test_issues_295_299.py::test_ingest_keeps_the_document_a_run_stored`

#### Scenario: The same page with tracking parameters
- **WHEN** a member ingests one page with and without tracking parameters
- **THEN** the workspace has one document for it
- **Slice:** S1
- **Tests:** `tests/test_issues_295_299.py::test_ingest_canonical_address_gives_one_document`

### Requirement: A research ingest is atomic and audited
A research ingest SHALL store all its documents or none. It SHALL emit one `research.ingested` event in the same transaction, with the actor, the run and the document count.

#### Scenario: Event
- **WHEN** a member ingests documents
- **THEN** one `research.ingested` event names the member, the run and the document count
- **Slice:** S3
- **Tests:** `tests/test_issues_295_299.py::test_ingest_leaves_one_event`

#### Scenario: A document is refused
- **WHEN** one address in the list is refused
- **THEN** no document, run or event is stored
- **Slice:** S3
- **Tests:** `tests/test_issues_295_299.py::test_ingest_is_atomic`

### Requirement: Decision tool texts match the approver rule
The texts of the MCP decision and publish tools SHALL say that the campaign creator decides, or any `admin` or `editor` when `team-collab` is on.

#### Scenario: Tool texts
- **WHEN** a client lists the MCP tools
- **THEN** no decision or publish tool text names an owner or says creator only
- **Slice:** S3
- **Tests:** `tests/test_issues_295_299.py::test_role_texts_match_the_rule`
