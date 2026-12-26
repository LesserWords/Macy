# integrations Specification

## Purpose
Manages third-party plugin configurations, credentials encryption, and port bindings per workspace.

## Requirements

### Requirement: Plugin settings and encrypted secrets management
The system SHALL configure plugins per port, render forms from the plugin's `Settings` JSON Schema (`SecretStr` as password inputs), validate settings and URLs (`safe_http`), test connectivity (`healthcheck()`), and store secrets using Fernet encryption without ever exposing secret values in UI, logs, services, or events.

#### Scenario: Render form from plugin Settings JSON Schema
- **WHEN** the owner selects a plugin for a port
- **THEN** field specifications are derived from its `Settings` JSON Schema with `SecretStr` (`format: password`) mapped to password inputs and `models_by_stage` mapped to per-stage model selectors

#### Scenario: Secrets are encrypted and never exposed
- **WHEN** integration credentials are saved
- **THEN** non-secret fields are stored in `settings`, secrets are Fernet-encrypted in `secrets`, and neither UI state, logs, `services` return values, nor `events` payloads ever contain raw secret values

#### Scenario: Test connection runs healthcheck and stores status
- **WHEN** Test connection is triggered for a configured port
- **THEN** the plugin's `healthcheck()` executes and `last_test_ok` and `last_tested_at` are persisted in `workspace_integrations`

#### Scenario: Missing required integration blocks pipeline run
- **WHEN** a pipeline stage requires an unconfigured port
- **THEN** the run becomes blocked with an integration missing status naming the port and an audit event is emitted

#### Scenario: Refusing private or metadata URLs in integration settings
- **WHEN** a URL setting in an integration points to a private, loopback, link-local, or cloud metadata address
- **THEN** saving or testing the integration is refused by `safe_http`

### Requirement: Port protocols and entry-point plugin discovery
The system SHALL define 7 typing.Protocol ports and discover plugins dynamically at runtime through standard Python entry points.

#### Scenario: Discover registered port plugins
- **WHEN** plugin registry discovers plugins for a port
- **THEN** registered plugins matching the port protocol are returned

#### Scenario: Fakes pass contract suites
- **WHEN** contract test suites execute against in-memory fake adapters
- **THEN** all contract assertions pass for each of the 7 ports

#### Scenario: MultiFernet key rotation preserves secret readability
- **WHEN** an encryption key rotation is executed with rotate-key
- **THEN** secrets are re-encrypted under the new primary key and remain decryptable

### Requirement: OpenRouter LLM gateway plugin
The system SHALL provide an OpenRouter LLM plugin implementing the LLMPort protocol and supporting per-stage model selection reflected in `usage_ledger.model`.

#### Scenario: OpenRouter passes LLM contract suite with recorded HTTP
- **WHEN** contract test suite executes against OpenRouter LLM adapter
- **THEN** healthcheck succeeds and structured completion returns valid result dictionary

#### Scenario: Changing LLM model for a stage updates usage ledger model
- **WHEN** the LLM model for a stage is changed in workspace integration settings
- **THEN** the next stage execution uses the configured stage model and records it in `usage_ledger.model`

### Requirement: Research source trials and plugin evaluation
The system SHALL evaluate candidate research source technologies against quantitative keep/drop criteria, recording decisions and evidence in architecture records and tech radar.

#### Scenario: RSSHub route evaluation for site_search sources
- **WHEN** RSSHub routes are evaluated against the 13 seed `site_search` sources in the optical retail industry pack
- **THEN** if fewer than 5 sources yield dated items, the `rsshub` profile is removed from Docker Compose and the drop decision is recorded in TECH-RADAR and ADR-003

#### Scenario: GDELT DOC 2.0 NewsSearch plugin evaluation with rate limiting against Brave
- **WHEN** the GDELT DOC 2.0 plugin is evaluated with a 1 request per 5 seconds rate limit over a 14-day window against Brave Search News for `pt-BR`
- **THEN** if unique relevant optical industry stories are below 20%, the plugin is dropped from production entry points and the empirical decision is recorded in TECH-RADAR and ADR-003

### Requirement: Docling PDF extractor trial evaluation
The system SHALL evaluate a candidate `docling` `ExtractorPort` plugin scoped exclusively to `application/pdf` documents in an optional Compose image/profile against 3 seed-source PDF fixtures, live open-PDF availability across `data` sources, monthly PDF brief volume (`>= 3 briefs/month`), and the single-VPS resource ceiling (`ADR-012`).

#### Scenario: Docling PDF Extractor evaluation across 3 seed data PDF fixtures and VPS criteria
- **WHEN** the `docling` `ExtractorPort` plugin is tested on 3 statistical PDF fixtures (IBGE, The Vision Council, public Euromonitor summary) and evaluated against live seed source PDF accessibility and the `2 vCPU / 4 GB RAM / 40 GB disk` VPS budget
- **THEN** if fewer than 3 seed `data` sources publish un-gated statistical PDFs, `< 3` briefs/month require PDF extraction, or the container footprint compromises the shared VPS memory budget, the `docling` Compose profile and production entry point are removed/omitted while the trial plugin, fixtures, comparator, and drop rationale are preserved in `spikes/trials/` and recorded in `TECH-RADAR.md` and `ADR-003`

### Requirement: OpenRouter structured calls use JSON-schema mode with a visible fallback
The OpenRouter LLM plugin SHALL request structured output through JSON-schema `response_format` rather than a forced tool call, and `structured_call` SHALL log a warning and include the response schema whenever it falls back to JSON mode.

#### Scenario: Structured completion requests JSON-schema output
- **WHEN** the OpenRouter adapter executes a structured completion
- **THEN** the request carries `response_format` of type `json_schema` and no `tool_choice`

#### Scenario: Fallback is visible and carries the schema
- **WHEN** the Instructor call fails and `structured_call` falls back to JSON mode
- **THEN** a warning is logged, the fallback request includes the response JSON Schema, and a validated result is returned

### Requirement: Universal OpenAI-compatible and local Ollama LLM plugins
The system SHALL provide `openai_compat` and `ollama` plugins implementing `LLMPort` registered under `macy.llm`, supporting structured `instructor` outputs, per-stage model selection, SSRF validation on custom base URLs, a per-call `unit_cost_usd` setting, and `$0.000000` cost tracking only when the endpoint host resolves only to loopback, RFC 1918 or IPv6 ULA addresses (not link-local, metadata or unspecified) (`ADR-016`, `ADR-031`, `F22 AC7`).

#### Scenario: Local Ollama LLM completes structured prompt with zero USD spend
- **WHEN** `ollama` executes `complete(prompt, schema=...)` against a configured local Ollama endpoint
- **THEN** it returns a validated structured response matching `schema` and records `$0.000000` cost in `usage_ledger`
- **Tests:** `tests/test_zero_key_llm_adapters.py::test_ollama_zero_key_healthcheck_and_structured_call`, `tests/test_llm_cost_and_key_scope.py::test_local_endpoint_records_zero_cost`

### Requirement: One-click integration stack presets
The system SHALL provide `services.apply_integration_preset` supporting `pocket_free`, `local_ollama`, and `pro_cloud` presets to configure workspace port bindings atomically (`ADR-031`, `F22 AC7`).

#### Scenario: Applying pocket_free preset binds zero-key plugins across workspace ports
- **WHEN** a workspace owner applies the `pocket_free` preset via `services.apply_integration_preset`
- **THEN** `news_search` (`gnews_rss`), `keyword_provider` (`autocomplete`), `feed_source` (`rss`), `extractor` (`trafilatura`), and `publisher` (`markdown_export`) are persisted for the workspace and `integration.preset_applied` is logged

### Requirement: Optional local LLM port
The registry SHALL expose an optional port `llm_local` for `ollama` and `openai_compat`. After `validate_llm_base_url`, `require_local_llm_url` SHALL resolve the base URL host and need every address loopback or RFC 1918 / ULA, none link-local, unspecified, multicast or metadata, at save and in `_resolve_llm_adapter(port="llm_local")`. It is set by `owner` or `admin`, not inheritable, and serves only `target=local`, with no fallback (`M18-06`, `ADR-047`).

#### Scenario: Local target uses the local port
- **WHEN** a workspace has `llm` set to `openrouter` and `llm_local` set to `ollama` at `http://192.168.1.20:11434` with `free_local` (#151), and an editor runs an AI action with `target=local`
- **THEN** the call uses the `ollama` adapter, and the `usage_ledger` row has vendor `custom` and cost `0`
- **Tests:** `tests/test_m18_06_llm_local.py::test_local_target_uses_llm_local`

#### Scenario: Plugin outside the allow-list
- **WHEN** an admin sets `llm_local` to `openrouter`
- **THEN** the save is refused with a validation error
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_plugin_allow_list`

#### Scenario: Paid public endpoint refused as local, for every plugin
- **WHEN** an admin sets `llm_local` to `openai_compat` with base URL `https://api.openai.com/v1`, or to `ollama` with base URL `https://openrouter.ai/api/v1`
- **THEN** each save is refused with a validation error that names the host
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_refuses_public_host`

#### Scenario: Metadata and link-local addresses refused
- **WHEN** an admin sets `llm_local` to a hostname that resolves to `169.254.169.254`, or to `http://[fd00:ec2::254]`, or to `http://0.0.0.0:11434`
- **THEN** each save is refused with a validation error, although Python's `is_private` is true for those addresses
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_refuses_metadata_and_link_local`

#### Scenario: Public default caught at call time
- **WHEN** `llm_local` is `ollama` with no saved base URL and `OLLAMA_BASE_URL` points to a public host
- **THEN** a `target=local` action fails with a validation error before any LLM call, and no `usage_ledger` row is written
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_rechecked_at_resolve`

#### Scenario: No local port, no fallback
- **WHEN** a workspace has `llm` set to `openrouter` and no `llm_local`, and an editor runs an AI action with `target=local`
- **THEN** the action fails with a validation error; no LLM call is made through `llm` or `OpenRouterLLM()`, and no `usage_ledger` row is written
- **Tests:** `tests/test_m18_06_llm_local.py::test_local_target_without_llm_local_fails`

#### Scenario: Editor cannot set the local port
- **WHEN** an `editor` sets `llm_local` through the API or the CLI (`integrations set --port llm_local`)
- **THEN** the call fails with `PERMISSION_DENIED` and the integration is unchanged
- **Tests:** `tests/test_m18_06_llm_local.py::test_editor_cannot_set_llm_local`

#### Scenario: Priced app refused as local
- **WHEN** an admin sets `llm_local` to `ollama` or `openai_compat` with `unit_cost_usd` above 0, or a saved priced row reaches the adapter build
- **THEN** the save, or the build, fails with a validation error that says the app must be free, the save writes no `llm_local` row, and the build makes no LLM call
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_refuses_a_priced_app`, `tests/test_m18_06_llm_local.py::test_priced_local_row_is_refused_when_the_adapter_is_built`

#### Scenario: LAN or private host needs free_local
- **WHEN** an admin sets `llm_local` to a LAN host such as `http://192.168.1.20:11434` without `free_local`
- **THEN** the save is refused with a validation error that names the **Free on a private (LAN) address** setting
- **Tests:** `tests/test_m18_06_llm_local.py::test_llm_local_lan_host_needs_free_local`

#### Scenario: Address re-checked at connect time
- **WHEN** a host name passed `require_local_llm_url` at build time, and the next connect resolves it to a public address (DNS rebinding)
- **THEN** the adapter refuses the connection before any request is sent
- **Tests:** `tests/test_m18_06_llm_local.py::test_a_name_that_moves_to_a_public_address_is_refused_at_connect`, `tests/test_llm_transport_pinning.py::test_rebinding_after_the_cache_expires_is_refused`

### Requirement: Operator environment keys reach only the plugin default endpoint
`plugin_config` SHALL refuse a workspace integration whose plugin `required_secrets` are not stored (non-empty) by the workspace while its stored `base_url` differs from the plugin's default `base_url`. A custom endpoint SHALL bring its own key. `ollama` SHALL never read `OPENAI_API_KEY`.

#### Scenario: Custom endpoint without a stored key is refused
- **WHEN** a workspace saves `openrouter`, `brave`, `tinyfish`, `dataforseo` or `openai_compat` with a custom `base_url` and no stored key
- **THEN** `plugin_config` raises an error naming the missing secret
- **AND** no adapter is built, so the environment key is never sent
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_custom_base_url_without_stored_key_is_refused`, `tests/test_llm_cost_and_key_scope.py::test_structured_call_refuses_env_key_on_custom_endpoint`, `tests/test_llm_cost_and_key_scope.py::test_empty_stored_key_counts_as_missing`, `tests/test_llm_cost_and_key_scope.py::test_default_url_variants_do_not_get_the_env_key`

#### Scenario: A refused endpoint fails the run and the connection test
- **WHEN** a run, the brief keyword step or Connected Apps **Test** meets that refusal
- **THEN** the run moves to `failed` with the message (the brief does not fall back to estimated keywords), and the integration gets `last_test_ok = false`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_run_with_refused_endpoint_fails_instead_of_staying_running`, `tests/test_llm_cost_and_key_scope.py::test_connection_test_records_refused_endpoint`, `tests/test_llm_cost_and_key_scope.py::test_brief_keywords_fail_on_refused_endpoint`

#### Scenario: Default endpoint may use the environment key
- **WHEN** a workspace saves a plugin at its default `base_url` with no stored key
- **THEN** `plugin_config` returns its `Settings` with the environment key
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_default_base_url_may_use_env_key`

#### Scenario: Custom endpoint with its own key is accepted
- **WHEN** a workspace saves a custom `base_url` with its own non-empty key
- **THEN** `plugin_config` returns its `Settings` with that key
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_custom_base_url_with_own_key_is_accepted`

#### Scenario: Ollama ignores OPENAI_API_KEY
- **WHEN** `ollama` has no `api_key` and `OPENAI_API_KEY` is set
- **THEN** the client is built with the key `ollama`
- **Tests:** `tests/test_llm_cost_and_key_scope.py::test_ollama_never_reads_openai_api_key`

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

### Requirement: The CLI saves integrations through the service
`macy integrations set` SHALL save every port through `services.save_integration`, so the CLI applies the admin role check and the URL checks of the REST route (#209).

#### Scenario: Editor on the CLI
- **WHEN** an `editor` runs `macy integrations set --port llm`
- **THEN** the command exits non-zero and stores nothing
- **Slice:** S5
- **Tests:** `tests/test_m18_06_llm_local.py::test_cli_editor_cannot_set_any_port`

#### Scenario: Metadata URL on the CLI
- **WHEN** an admin runs `macy integrations set --port llm` with a cloud-metadata base URL
- **THEN** the command exits non-zero and stores nothing
- **Slice:** S5
- **Tests:** `tests/test_m18_06_llm_local.py::test_cli_refuses_metadata_url_on_llm`
