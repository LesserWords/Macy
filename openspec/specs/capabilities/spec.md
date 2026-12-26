# capabilities Specification

## Purpose
Manages modular capability plugins (`core-compliance`, `seo-audit`, `editorial-pipeline`, `route-monitors`), per-workspace feature switchboards, zero-Docker stateless CLI/MCP execution (`Path B`), and guided URL auto-seed onboarding (`Path A`) (`ADR-029`, `ADR-030`, `ADR-031`, `F22`).

## Requirements

### Requirement: Dual-path modular capability baseline (F22)
The system SHALL organize product features into discoverable capability plugins (`core-compliance`, `seo-audit`, `editorial-pipeline`, `route-monitors`), allow per-workspace capability toggling (`Path A`), and provide zero-database stateless execution for `core-compliance` and `seo-audit` (`Path B`).

#### Scenario: Capability plugins and dual-path execution are supported
- **WHEN** `discover_capabilities()` inspects registered plugins or a user executes `audit` / `import-draft` via `--stateless` (`Path B`) or configures a workspace switchboard (`Path A`)
- **THEN** all 4 built-in capability plugins are recognized with `core-compliance` always enabled, stateless commands complete without PostgreSQL, and workspace switchboard updates persist in `workspaces.config`

### Requirement: Dynamic surface filtering across Admin UI, CLI, and MCP
The system SHALL filter visible Admin UI sidebar screens, active integration port requirements, and registered MCP tools according to the active workspace's `enabled_capabilities`, and SHALL reject direct invocations of tools belonging to disabled capabilities with `CAPABILITY_DISABLED`.

#### Scenario: Disabled capability hides UI screens and blocks MCP tool execution
- **WHEN** a workspace disables `editorial-pipeline`
- **THEN** Admin UI navigation omits editorial screens (`Weekly Report`, `Draft Review`, `Campaigns`, `Sources`), MCP discovery omits editorial tools for that workspace, and calling `macy_generate_draft` directly returns structured error `CAPABILITY_DISABLED`

### Requirement: Guided first-boot setup wizard and website URL auto-seeding (Path A)
The system SHALL provide an atomic onboarding bootstrap service (`services.bootstrap_onboarding`), website URL + sitemap auto-seeding (`autoseed_from_url`), CLI command `macy init`, and a bilingual (`pt-BR`/`en-US`) 3-step Setup Wizard when no workspaces exist.

#### Scenario: First-boot wizard or CLI init creates owner, capabilities, preset, and auto-seeded brand
- **WHEN** `services.bootstrap_onboarding` or `macy init` runs against an empty database with a target website URL
- **THEN** the owner user, workspace, `enabled_capabilities`, and integration preset are created in one transaction, and `autoseed_from_url` fetches the homepage and sitemap via `safe_http` to seed `brand_profiles` (`v1`) and `content_inventory`

### Requirement: Capability plugin discovery and workspace switchboard
The system SHALL discover capability plugins registered under `macy.capabilities` (`core-compliance`, `seo-audit`, `editorial-pipeline`, `route-monitors`), organize optional dependencies under composable extras in `pyproject.toml`, enforce `core-compliance` as always enabled, and persist per-workspace capability selections in `workspaces.config.enabled_capabilities`.

#### Scenario: Discovering built-in capability plugins and composable extras
- **WHEN** `discover_capabilities()` runs against `pyproject.toml`
- **THEN** `core-compliance`, `seo-audit`, `editorial-pipeline`, and `route-monitors` are returned with declared ports and surface bindings, and `core-compliance` has `always_enabled = true`

#### Scenario: Updating workspace capability switchboard persists configuration
- **WHEN** a workspace owner updates enabled capabilities to `["seo-audit"]` via `services.set_enabled_capabilities`
- **THEN** `core-compliance` is automatically included alongside `seo-audit`, `workspaces.config.enabled_capabilities` is saved, and `workspace.capabilities_updated` is recorded in `events`

### Requirement: Stateless CLI and MCP execution for deterministic capabilities (Path B)
The system SHALL provide `--stateless` (and `MACY_STATELESS=true`) execution across CLI (`macy audit`, `macy import-draft`) and `stdio` MCP (`macy mcp --stateless`) so `core-compliance` and `seo-audit` execute with zero PostgreSQL connection or Docker container.

#### Scenario: Stateless CLI and MCP run SEO audit, crawl, and draft compliance with no database
- **WHEN** `macy audit <url> [--crawl] --stateless`, `macy import-draft <file> --stateless`, or `macy mcp --stateless` invokes `macy_audit_url`, `macy_crawl_site`, `macy_evaluate_draft`, or `macy_import_draft` with `DATABASE_URL` unset
- **THEN** the checks, JSON-LD generation, single-URL audit, and bounded BFS crawl complete with exit status `0` and zero `psycopg` connections

### Requirement: Atomic onboarding bootstrap and init CLI (Path A)
The system SHALL provide `services.bootstrap_onboarding` and `macy init` to atomically provision the initial owner account, workspace, `enabled_capabilities`, and integration preset when no workspaces exist, refusing unauthenticated execution once a workspace is present (`ADR-031`, `F22 AC8`).

#### Scenario: Bootstrap onboarding creates owner, workspace, capabilities, and preset atomically
- **WHEN** `services.bootstrap_onboarding` or `macy init` runs against an empty database
- **THEN** the owner user, workspace, membership, selected `enabled_capabilities`, and integration preset commit in a single transaction, and subsequent unauthenticated calls are rejected

### Requirement: Default-disabled opt-in capability plugins for zero-bloat Solo Pocket
`CapabilityManifest` SHALL support `default_enabled: bool = True` so opt-in multi-user plugins such as `team-collab` (`default_enabled = False`) are discovered in `macy.capabilities` without activating automatically in Solo Pocket (`pocket_free` / `local_ollama`) or workspaces with unset `enabled_capabilities` (`ADR-029`, `ADR-030`, `ADR-037`, `F22`).

#### Scenario: team-collab capability stays disabled by default until explicitly enabled
- **WHEN** `discover_capabilities()` runs or `get_enabled_capabilities()` evaluates a workspace where `enabled_capabilities` is unset (or bootstrapped via Solo Pocket defaults)
- **THEN** `team-collab` is present in `discover_capabilities()` with `default_enabled = False`, omitted from default active capabilities, and activated only when explicitly included in `set_enabled_capabilities`

### Requirement: Surface bindings for team-collab capability
`TeamCollabCapability` (`team-collab`) SHALL declare `ui_screens = ("team",)` and `cli_commands = ("invite",)` so workspaces with `team-collab` disabled omit the **Team & Invites** UI navigation item (`ADR-029`, `ADR-037`, `F22`).

#### Scenario: Disabling team-collab hides Team & Invites from Admin UI navigation
- **WHEN** `allowed_ui_screens()` or `filter_nav_labels()` evaluates a workspace without `team-collab` enabled
- **THEN** `"team"` is excluded from visible sidebar navigation and included once `team-collab` is enabled

### Requirement: Capability flags are an authorization boundary in services
The system SHALL map every service that an optional capability manifest owns to that capability in one table built from the manifests, SHALL check the capability in the same step as the role check before any work, and SHALL raise `CapabilityDisabled` (a `PermissionError`) when the workspace has the capability off (`ADR-042`, `F22`).

#### Scenario: Owned services need one map entry
- **WHEN** a capability manifest lists a service it owns
- **THEN** the service has exactly one `ACTION_CAPABILITY` entry naming that capability, and an `ACTION_ROLES` entry; core services have no entry
- **Tests:** `tests/test_m16_01_capability_enforcement.py::test_every_owned_service_has_one_capability_entry`

#### Scenario: Capability off denies even an admin before work
- **WHEN** an admin calls any owned service in a workspace that has its capability off
- **THEN** the call fails with `CapabilityDisabled` before any database write, model call, or HTTP fetch
- **Tests:** `tests/test_m16_01_capability_enforcement.py::test_admin_is_denied_every_owned_service_when_capability_is_off`, `tests/test_m16_01_capability_enforcement.py::test_capability_on_does_not_deny_owned_services`

#### Scenario: Every surface reports the same refusal
- **WHEN** the Studio API or an MCP tool reaches a service whose capability is off
- **THEN** the Studio API returns `403` with code `CAPABILITY_DISABLED` and MCP returns `CAPABILITY_DISABLED`
- **Tests:** `tests/test_m16_01_capability_enforcement.py::test_studio_api_returns_403_capability_disabled`, `tests/test_m16_01_capability_enforcement.py::test_mcp_maps_capability_disabled`

### Requirement: M18-06 services have a role, and only pipeline services a capability
Every service added by `M18-06` SHALL have an `ACTION_ROLES` entry. `build_brief_ai_action`, `run_brief_ai_action`, `get_brief_for_idea`, `rerun_stage` and `estimate_campaign_cost` SHALL be `editorial-pipeline` manifest `services`. Draft AI actions, proposals, image slots and `list_publications` are core: no manifest `services` entry; their MCP tools go in `core-compliance` `mcp_tools`. `build_ai_action` and `run_ai_action` SHALL reject brief kinds (`M18-06`, `ADR-042`).

#### Scenario: Every new service is placed
- **WHEN** the test lists the `M18-06` services
- **THEN** each has an `ACTION_ROLES` entry; the pipeline services map to `editorial-pipeline` in `ACTION_CAPABILITY`; the core services are absent from it; and `tests/test_m16_01_capability_enforcement.py` still passes
- **Tests:** `tests/test_m18_06_placement.py::test_new_services_have_role_and_capability`, `tests/test_m16_01_capability_enforcement.py::test_every_owned_service_has_one_capability_entry`

#### Scenario: Capability off
- **WHEN** `editorial-pipeline` is off and a member previews or runs a brief AI action or re-runs a stage through the API, or regenerates a brief through the CLI (`brief --force`) or MCP (`macy_get_editorial_brief`)
- **THEN** each surface fails with `CapabilityDisabled` before any LLM call or write
- **Tests:** `tests/test_m18_06_brief.py::test_m18_06_brief_actions_need_editorial_pipeline`, `tests/test_m18_06_runs.py::test_rerun_stage_needs_editorial_pipeline`

#### Scenario: Brief kind sent to the draft service
- **WHEN** a caller passes `regenerate_brief` to `build_ai_action` or `run_ai_action`
- **THEN** the call fails with a validation error that names `build_brief_ai_action`
- **Tests:** `tests/test_m18_06_placement.py::test_draft_action_rejects_brief_kind`
