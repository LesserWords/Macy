# integrations Delta Specification

## ADDED Requirements

### Requirement: Workspaces inherit integrations from a parent workspace
The system SHALL let a workspace link each inheritable port (`llm`, `news_search`, `extractor`, `keyword_provider`, `feed_source`) to a parent workspace and SHALL resolve the effective plugin, settings, and secrets at read time without copying or returning secrets (`ADR-046`).

#### Scenario: Child without its own app uses the parent's app
- **WHEN** a child workspace has a link for `llm` and no own `llm` row
- **THEN** `plugin_config` returns the parent's plugin, settings, and decrypted secrets
- **AND** a key change in the parent reaches the child without another save
- **Tests:** `tests/test_m18_05_integration_inheritance.py::test_child_uses_parent_app_and_sees_rotation`

#### Scenario: Own key wins and own settings reuse the parent key
- **WHEN** the child has its own row with a stored secret
- **THEN** the own row is used
- **AND** when the own row has no secret, the parent row uses the same plugin, and the own settings differ at most in model choice on `openrouter`, the own settings combine with the parent secrets
- **Tests:** `tests/test_m18_05_integration_inheritance.py::test_resolution_order`, `tests/test_m18_05_integration_inheritance.py::test_child_cannot_change_cost_or_policy_with_the_parent_key`

#### Scenario: Parent key never goes with child-changed settings
- **WHEN** a child's own row has no secret and any setting differs from the parent's (for example `base_url`, `unit_cost_usd`, `data_policy`, or an `openai_compat` model), except `default_model` or `models_by_stage` on `openrouter`
- **THEN** the parent's secrets are not used for that row, and Test connection fails with "Needs key"
- **Tests:** `tests/test_m18_05_integration_inheritance.py::test_parent_key_never_goes_to_another_endpoint`, `tests/test_m18_05_integration_inheritance.py::test_child_cannot_change_cost_or_policy_with_the_parent_key`, `tests/test_m18_05_integration_inheritance.py::test_only_priced_model_settings_may_differ_from_the_parent`, `tests/test_m18_05_integration_inheritance.py::test_child_cannot_pick_an_unpriced_model_with_the_parent_key`

#### Scenario: Links require admin rights in both workspaces
- **WHEN** a user who is not `owner` or `admin` of the parent tries to link a child to it
- **THEN** the service refuses with `PermissionError` and stores no link
- **AND** a stored link stops resolving once its creator is no longer `owner` or `admin` of the parent
- **Tests:** `tests/test_m18_05_integration_inheritance.py::test_link_requires_admin_in_both_workspaces`, `tests/test_m18_05_integration_inheritance.py::test_link_inactive_after_parent_role_removed`

#### Scenario: Brand destinations are never inherited
- **WHEN** a link is requested for `publisher` or `analytics_source`
- **THEN** the request is refused
- **Tests:** `tests/test_m18_05_integration_inheritance.py::test_publisher_not_inheritable`

#### Scenario: Test connection passes for an inherited app
- **WHEN** the owner runs Test connection on an inherited port whose parent has a valid key
- **THEN** the check passes, the result is stored on the link, and Connected Apps shows **Inherited from** the parent workspace name
- **Tests:** `tests/test_m18_05_integration_inheritance.py::test_inherited_test_connection_passes`

#### Scenario: Spend stays per child workspace
- **WHEN** a child workspace makes an LLM call through an inherited app
- **THEN** the `usage_ledger` row and spend caps use the child `workspace_id`
- **Tests:** `tests/test_m18_05_integration_inheritance.py::test_usage_ledger_stays_with_child`
