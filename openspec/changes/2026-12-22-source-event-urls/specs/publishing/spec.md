# publishing Delta Specification

## ADDED Requirements

### Requirement: A published address holds no app credential
The address of an exported article SHALL NOT take over the user part or query of the app address. The `article.published` event and the stored publication SHALL hold the published address without its user part. All of them SHALL keep the fragment of the address.

#### Scenario: App address with a user part and a query
- **WHEN** an article is exported by an app whose address has a user part and a query
- **THEN** the published address has the scheme, host, path, fragment and article name only
- **Slice:** S3
- **Tests:** `tests/test_source_event_urls.py::test_exported_article_address_has_no_credential_of_the_app`

#### Scenario: Address with a user part from the site
- **WHEN** the site answers with an address that has a user part and a query
- **THEN** the event and the stored publication hold the address with its query and fragment, and without the user part
- **Slice:** S3
- **Tests:** `tests/test_source_event_urls.py::test_published_event_holds_no_user_part`

#### Scenario: Address that can hide a credential
- **WHEN** the site answers with an address that does not parse, or that has an `@` after its host other than at the start of a path part
- **THEN** the event holds `hidden address`, and the stored publication holds no address, also when it had one before
- **Slice:** S4
- **Tests:** `tests/test_source_event_urls.py::test_published_event_holds_no_user_part`, `tests/test_source_event_urls.py::test_address_that_can_hide_a_credential_is_not_shown`, `tests/test_source_event_urls.py::test_address_without_a_credential_stays_as_it_is`, `tests/test_source_event_urls.py::test_stored_article_address_goes_when_the_new_one_is_hidden`

#### Scenario: Published again without an address
- **WHEN** an article is published again and the site answers without an address
- **THEN** the stored publication keeps its address, without a user part
- **Slice:** S4
- **Tests:** `tests/test_publishing.py::test_republish_answer_decides_the_stored_address`

#### Scenario: Export app with an address that cannot be read
- **WHEN** an article is exported by an app whose address has a bad port or can hide a credential
- **THEN** the publication fails with a text that names the cause and the repair, and no file is written
- **Slice:** S4
- **Tests:** `tests/test_source_event_urls.py::test_export_with_an_address_that_cannot_be_read_is_refused`
