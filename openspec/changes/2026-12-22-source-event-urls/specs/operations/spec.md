# operations Delta Specification

## ADDED Requirements

### Requirement: Error reports hold no captured variables or requests
A Sentry report SHALL NOT hold local variables of stack frames, request bodies or the trail of outgoing HTTP requests.

#### Scenario: Failed request with a key in its address
- **WHEN** an outgoing request fails and the error is reported
- **THEN** the report holds the error text and other breadcrumbs, and no path or query of the address
- **Slice:** S1
- **Tests:** `tests/test_source_event_urls.py::test_error_report_holds_no_feed_url`
