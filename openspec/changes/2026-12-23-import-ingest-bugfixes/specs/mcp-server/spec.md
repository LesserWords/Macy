# mcp-server Delta Specification

## ADDED Requirements

### Requirement: A research ingest keeps stored documents
A research ingest SHALL look up each document by its canonical address. When the workspace has it, the ingest SHALL link the research record to it, leave it unchanged, and name it in `reused_document_ids`. When the run already has a record for it, the ingest SHALL keep that record and return its ID. Limit: a document that an older ingest stored under a non-canonical address is not found, so the page gets a second document.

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

#### Scenario: The run already has a record for the address
- **WHEN** a member ingests, into an existing run, an address that the run already extracted
- **THEN** the research record of the run does not change and the result returns its ID
- **Slice:** S1
- **Tests:** `tests/test_issues_295_299.py::test_ingest_keeps_the_record_a_run_extracted`

#### Scenario: Two variants of one address in one ingest
- **WHEN** one ingest holds the same page twice
- **THEN** the run has one record, from the first entry
- **Slice:** S1
- **Tests:** `tests/test_issues_295_299.py::test_ingest_keeps_the_first_of_two_variants`

### Requirement: A research ingest reports entries it could not use in full
The result SHALL give the statuses of each reused document in `reused_documents`. `entry_warnings` SHALL name, by position in the call, each entry whose text was not stored (`same_address`: an earlier entry has the address; `record_kept`: the run has a record for it) and each entry whose status keeps it out of scoring (`not_scorable`). It does not predict the later scoring filters for rejected ideas and published articles.

#### Scenario: The stored document cannot be scored
- **WHEN** a member ingests an address whose stored document was not fetched
- **THEN** the result gives its statuses and a `not_scorable` warning for the entry
- **Slice:** S6
- **Tests:** `tests/test_issues_295_299.py::test_ingest_names_a_document_that_cannot_be_scored`

#### Scenario: The run keeps its own failed record
- **WHEN** a member ingests, into an existing run, an address whose record in that run is failed
- **THEN** the entry has the warnings `record_kept` and `not_scorable`
- **Slice:** S6
- **Tests:** `tests/test_issues_295_299.py::test_ingest_names_a_record_it_kept`

#### Scenario: Two entries with one address
- **WHEN** two entries of one ingest have the same canonical address
- **THEN** the second entry has the warning `same_address`
- **Slice:** S6
- **Tests:** `tests/test_issues_295_299.py::test_ingest_names_an_entry_with_a_repeated_address`

### Requirement: Import and adaptation name reused documents
A draft import and a draft adaptation SHALL return `reused_document_ids` and `reused_documents` for the sources that the workspace already stored before the call: the `source_urls` of an adapted draft, and the `sources` argument of the services.

#### Scenario: A source is already stored
- **WHEN** a member imports or adapts a draft with a source that the workspace already stores
- **THEN** the result names that document with its statuses, and does not name the new sources
- **Slice:** S6
- **Tests:** `tests/test_issues_295_299.py::test_import_and_adapt_name_a_reused_document`

### Requirement: A research ingest is atomic and audited
A research ingest SHALL store all its documents or none. It SHALL emit one `research.ingested` event in the same transaction, with the actor, the run and the document count. It SHALL check every address before its first write, and SHALL write documents in the order of their canonical addresses.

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

#### Scenario: Address checks come first
- **WHEN** a member ingests documents
- **THEN** every address is checked before the run or a document is stored
- **Slice:** S6
- **Tests:** `tests/test_issues_295_299.py::test_ingest_checks_every_address_before_it_writes`

#### Scenario: One write order
- **WHEN** a member ingests addresses in any order
- **THEN** the documents are written in address order and the result keeps the order of the call
- **Slice:** S6
- **Tests:** `tests/test_issues_295_299.py::test_ingest_writes_in_address_order`

### Requirement: The mock store supports the ingest flow
With `--mock`, a client SHALL be able to ingest, score and list the ideas of that ingest. Scoring without a run ID SHALL pick the run by the same rule as the real store.

#### Scenario: Ingest, score and list in the mock store
- **WHEN** a client ingests a document with `--mock`, scores it and lists the ideas of that run
- **THEN** the list has the idea of that document
- **Slice:** S6
- **Tests:** `tests/test_issues_295_299.py::test_mock_store_scores_an_ingest`

### Requirement: Decision tool texts match the approver rule
The texts of the MCP approval, decision and publish tools SHALL say that the campaign creator decides, or any `admin` or `editor` when `team-collab` is on.

#### Scenario: Tool texts
- **WHEN** a client lists the MCP tools
- **THEN** no approval, decision or publish tool text names an owner or says creator only
- **Slice:** S3
- **Tests:** `tests/test_issues_295_299.py::test_role_texts_match_the_rule`
