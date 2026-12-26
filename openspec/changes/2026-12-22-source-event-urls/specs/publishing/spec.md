# publishing Delta Specification

## ADDED Requirements

### Requirement: A published address holds no app credential
The address of an exported article SHALL NOT take over the user part or query of the app address. The `article.published` event SHALL hold the published address without its user part.

#### Scenario: App address with a user part and a query
- **WHEN** an article is exported by an app whose address has a user part and a query
- **THEN** the published address has the scheme, host, path and article name only
- **Slice:** S3
- **Tests:** `tests/test_source_event_urls.py::test_exported_article_address_has_no_credential_of_the_app`

#### Scenario: Address with a user part from the site
- **WHEN** the site answers with an address that has a user part and a query
- **THEN** the event holds the address with its query and without the user part
- **Slice:** S3
- **Tests:** `tests/test_source_event_urls.py::test_published_event_holds_no_user_part`
