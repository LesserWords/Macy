# sources Delta Specification

## ADDED Requirements

### Requirement: Source events hold no URL credential
A `settings.changed` event of a source SHALL hold only the scheme, host and port of `url` and `feed_url`. It SHALL say for each of the two fields whether the stored value changed.

#### Scenario: Source created or edited with a credential in its URL
- **WHEN** an admin creates or edits a source whose URL has a user part or a query key
- **THEN** no event of that source holds the credential, the path or the query
- **Slice:** S1
- **Tests:** `tests/test_source_event_urls.py::test_source_events_hold_no_url_credential`

#### Scenario: Change hidden by masking
- **WHEN** an edit changes only the path, query or user part of one URL
- **THEN** the event says that this URL changed and that the other did not
- **Slice:** S1
- **Tests:** `tests/test_source_event_urls.py::test_url_only_change_stays_visible`

#### Scenario: Source switched on or off
- **WHEN** an admin switches a source off
- **THEN** the event holds the masked URLs and says that neither changed
- **Slice:** S1
- **Tests:** `tests/test_source_event_urls.py::test_switching_a_source_off_masks_its_urls`

#### Scenario: Stored URL that does not parse
- **WHEN** a stored URL has an invalid host or port, or an `@` after its host
- **THEN** the event says `hidden address`, still names the source domain, and the write succeeds
- **Slice:** S1
- **Tests:** `tests/test_source_event_urls.py::test_unparsable_stored_url_is_audited_without_its_text`

### Requirement: Feed failures hold no URL credential
A failed feed fetch SHALL NOT write the user part, path or query of the feed URL to a log line, to the run error, to a run event or to an error report.

#### Scenario: Every feed of a run fails
- **WHEN** a run fails because its feed refuses the request or has a malformed address
- **THEN** the log, the run error and the `run.failed` event hold no part of the credential, and the run error and the event name the source domain
- **Slice:** S1
- **Tests:** `tests/test_source_event_urls.py::test_failed_feed_leaves_no_credential_in_run_or_log`

#### Scenario: Error report
- **WHEN** a failed feed is reported to Sentry
- **THEN** the report holds no part of the credential
- **Slice:** S1
- **Tests:** `tests/test_source_event_urls.py::test_error_report_holds_no_url_credential`

#### Scenario: Feed refused on save
- **WHEN** an admin saves a source whose address or domain is not valid, or whose feed cannot be fetched or is not a feed
- **THEN** the error names at most the scheme, host and port
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_refused_feed_is_named_by_its_origin`, `tests/test_source_event_urls.py::test_source_address_that_is_no_url_is_not_repeated`, `tests/test_source_event_urls.py::test_source_domain_that_is_an_address_is_not_repeated`
