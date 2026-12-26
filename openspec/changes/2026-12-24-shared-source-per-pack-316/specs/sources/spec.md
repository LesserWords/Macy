## ADDED Requirements

### Requirement: A shared source is unique per pack and domain
Each industry pack SHALL have its own shared source for each domain that it lists (`F04`).

#### Scenario: Two packs list one domain
- **WHEN** two packs that list the same domain are seeded in either order
- **THEN** each pack has its own shared source, and a workspace of each pack reads its own
- **Slice:** S1
- **Tests:** `tests/test_issue_316_pack_domain.py::test_each_pack_reads_its_own_source_for_a_shared_domain`

#### Scenario: Duplicate domain in one pack
- **WHEN** a second shared source is added with a domain of the same pack
- **THEN** it is rejected
- **Slice:** S1
- **Tests:** `tests/test_schema_constraints.py::test_sources_unique_per_scope`

## MODIFIED Requirements

### Requirement: Source registration and validation
The system SHALL validate feed URLs, site search domains, tier, role, and domain uniqueness across pack and workspace sources, display role descriptions in the admin UI, and allow owners to edit or disable sources.

#### Scenario: Feed source URL must parse and fetch
- **WHEN** a feed source is added
- **THEN** the feed URL is fetched via safe HTTP and verified to parse, or saving fails
- **Tests:** `tests/test_services.py::test_save_source_validation_matrix`

#### Scenario: Site search source requires a valid domain
- **WHEN** a `site_search` source is saved without a valid domain
- **THEN** saving fails with a validation error naming the domain requirement
- **Tests:** `tests/test_services.py::test_save_source_validation_matrix`

#### Scenario: Tier and role are required and role descriptions are shown in UI
- **WHEN** a source is saved without a valid tier (`1`, `2`, or `3`) or role (`news`, `company`, `data`, `management`)
- **THEN** saving fails, and the Sources UI displays localized help text describing each role
- **Tests:** `tests/test_services.py::test_save_source_validation_matrix`

#### Scenario: Source can be disabled by the owner
- **WHEN** an owner disables a source in the Sources screen
- **THEN** the source's `enabled` flag is persisted as `false` so subsequent runs skip it
- **Tests:** `tests/test_services.py::test_save_source_and_list_sources_lifecycle_and_unique_domain`

#### Scenario: Duplicate domain in same scope is rejected
- **WHEN** a second source is added with a domain already registered in the same workspace, or in the same pack for shared sources
- **THEN** the second source is rejected by a unique index
- **Tests:** `tests/test_services.py::test_save_source_and_list_sources_lifecycle_and_unique_domain`, `tests/test_schema_constraints.py::test_sources_unique_per_scope`
