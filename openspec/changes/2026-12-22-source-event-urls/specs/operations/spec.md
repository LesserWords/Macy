# operations Delta Specification

## ADDED Requirements

### Requirement: Error reports hold no captured variables or requests
A Sentry report SHALL NOT hold local variables of stack frames, request bodies, the command line or the trail of outgoing HTTP requests.

#### Scenario: Failed request with a key in its address
- **WHEN** a feed, sitemap or onboarding request fails and the error is reported, alone or as the cause of an API error
- **THEN** the report holds the error text and other breadcrumbs, and no path or query of the address
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_error_report_holds_no_url_credential`, `tests/test_source_event_urls.py::test_trail_of_requests_is_dropped_from_reports`

#### Scenario: Failed CLI command
- **WHEN** a CLI command starts
- **THEN** reports get a tag with the name of the command, and none of its arguments
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_cli_tags_reports_with_the_command_name_only`

#### Scenario: Malformed JSON on the command line
- **WHEN** an operator gives malformed JSON to `integrations set`
- **THEN** the command prints an error without the given text and ends with code 1
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_cli_reports_malformed_app_json_without_its_text`

### Requirement: Fetch errors and logs name only the origin
An error or log line about a feed, sitemap, crawl, article page, page title, AI app or onboarding request SHALL NOT hold the user part, path or query of its address.

#### Scenario: Sitemap import
- **WHEN** a sitemap is not valid XML, a child sitemap cannot be read or a page title cannot be fetched
- **THEN** the error or log line names the scheme, host and port only
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_sitemap_logs_and_errors_name_no_path`, `tests/test_source_event_urls.py::test_broken_sitemap_names_no_path`

#### Scenario: Text behind the host
- **WHEN** the host part of an address holds a character that no host name has, such as `;` or `&`
- **THEN** events show `hidden address`, and the address is refused with an error that does not repeat it
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_text_behind_the_host_is_hidden`, `tests/test_source_event_urls.py::test_address_with_a_non_ascii_host_stays_visible`

#### Scenario: Refused address
- **WHEN** an address has no scheme, has a tab or a line end in its user part, has a host that does not parse, or has a user name and password
- **THEN** the refusal does not repeat any part of the credential, and says that credentials in an address are not supported when that is the cause
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_refused_url_is_not_repeated`, `tests/test_source_event_urls.py::test_refused_ai_app_address_is_not_repeated`, `tests/test_source_event_urls.py::test_stored_ai_app_address_that_does_not_parse_is_not_repeated`, `tests/test_source_event_urls.py::test_address_with_credentials_says_they_are_not_supported`, `tests/test_source_event_urls.py::test_host_that_python_refuses_is_not_repeated`, `tests/test_source_event_urls.py::test_sitemap_entry_with_a_host_that_python_refuses_is_not_repeated`

#### Scenario: Redirect check
- **WHEN** a request address has a user part
- **THEN** the redirect check compares and names the host only, also for an IPv6 address
- **Slice:** S2
- **Tests:** `tests/test_source_event_urls.py::test_redirect_check_compares_hosts_without_credentials`, `tests/test_source_event_urls.py::test_same_host_redirect_works_for_an_ipv6_address`

#### Scenario: Crawl or research of a page
- **WHEN** a crawl cannot read its sitemap, evidence of a page cannot be read, or a crawl or article address is refused
- **THEN** the log and the error name at most the scheme, host and port
- **Slice:** S3
- **Tests:** `tests/test_source_event_urls.py::test_crawl_log_names_the_origin_of_its_sitemap`, `tests/test_source_event_urls.py::test_refused_crawl_address_is_not_repeated`, `tests/test_source_event_urls.py::test_evidence_logs_name_the_origin_of_a_page`, `tests/test_source_event_urls.py::test_refused_article_address_is_not_repeated`

#### Scenario: Failed write of a page
- **WHEN** a page cannot be written to the database
- **THEN** the error names the workspace, not the address
- **Slice:** S4
- **Tests:** `tests/test_source_event_urls.py::test_failed_document_write_names_the_workspace_only`

#### Scenario: Link or redirect that does not parse
- **WHEN** a page has a link, or a server answers with a redirect, whose host does not parse
- **THEN** the link is skipped, the redirect is refused with a fixed text, and the crawl goes on
- **Slice:** S5
- **Tests:** `tests/test_source_event_urls.py::test_page_link_with_a_host_that_python_refuses_is_skipped`, `tests/test_source_event_urls.py::test_crawl_goes_on_after_a_redirect_that_python_refuses`, `tests/test_source_event_urls.py::test_redirect_to_a_host_that_python_refuses_is_a_refused_address`, `tests/test_source_event_urls.py::test_redirect_check_does_not_repeat_a_host_that_python_refuses`

### Requirement: Logs hold no address of an outgoing request
Each Macy process SHALL keep the INFO request lines of its HTTP clients out of its log.

#### Scenario: Request of an AI app
- **WHEN** a process sends a request and its log level is INFO
- **THEN** the log holds no line about that request, and other INFO lines stay
- **Slice:** S3
- **Tests:** `tests/test_source_event_urls.py::test_log_of_the_mcp_server_holds_no_request_address`, `tests/test_source_event_urls.py::test_each_process_keeps_request_addresses_out_of_its_log`

### Requirement: Monitor events hold no URL credential
An event of a page monitor SHALL hold the address without its user part, query and fragment.

#### Scenario: Monitored page with a key in its address
- **WHEN** a monitor finds a lower score, a new error or a certificate that expires
- **THEN** the event holds the scheme, host, port and path only, or `hidden address` when the address does not parse
- **Slice:** S3
- **Tests:** `tests/test_source_event_urls.py::test_monitor_events_hold_no_url_credential`
