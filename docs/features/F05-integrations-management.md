# F05 — Integrations management

**Status:** Done (`M0-06`, `M0-07`, `M1-06`, `M4-07`, `M6-02`–`M6-03`, `M7-03` zero-key adapters & presets delivered) · **Milestone:** M0, M1, M4, M6, M7 · **Plan items:** M0-06, M0-07, M1-06, M4-07, M6-02, M6-03, M7-03, M18-05 · **ADRs:** 005, 007, 008, 028, 031, 046 · **OpenSpec capability:** `integrations`

## User story
As an owner, I connect the external services myself, entering keys once and testing them. That covers the OpenRouter LLM (and its model for each stage), news search, keywords and publisher.

## Scope
- In:
  - per-port plugin choice;
  - a form generated from the plugin's `Settings`;
  - encrypted secrets that are never shown again;
  - Test connection;
  - model per stage;
  - `cli integrations set`;
  - key rotation;
  - inheritance of apps from a parent workspace per port (`M18-05`, `ADR-046`).
- Out: OAuth-based integrations (e.g. Google Search Console) until Phase 4.

## Acceptance criteria
- **AC1** WHEN the owner picks a plugin for a port, THEN a form is rendered from its `Settings` JSON Schema, with `SecretStr` fields as password inputs.
- **AC2** WHEN it is saved, THEN non-secret fields go to `settings` and secrets are Fernet-encrypted in `secrets`. Neither the UI, the logs, `services` nor `events` ever contain a secret value. A credential sent in `settings` is stored in `secrets` too. An empty credential keeps the stored value, and `null` in `secrets` clears it (API and `integrations set`). An error about settings names the fields, not their values: on save, on Test connection and in a failed run. A run or a brief fails when stored settings are refused. Only settings that the plugin declares are shown. A plugin field with a credential-like name or the format `password` must be a `SecretStr`, or the app is not saved. A plugin lists the exceptions to the name rule in `plain_settings`. A secret with a line break, a NUL or another control character is not saved. One line break at the end of a paste is dropped first. A plugin lists the secrets that have lines, such as a JSON file, in `multiline_secrets`, and the keys that it sends in a header in `header_secrets`: these are saved without the spaces around them, and a character that HTTP refuses is an error. An AI app whose stored key cannot be sent in a header fails with a fixed text before a request. The text says who corrects the key: an admin in the app, or the operator in the environment.
- **AC3** WHEN Test connection is clicked, THEN the plugin's `healthcheck()` runs and `last_test_ok` / `last_tested_at` are stored.
- **AC4** WHEN a run needs a port that has no configured plugin, THEN the run becomes `blocked(integration_missing:<port>)` and a `run.failed` event names the port. WHEN the saved AI app address is refused (AC7), THEN the run fails, also a run from a chat, and a draft check or import stops before anything changes. The error names the cause and the repair: an admin saves the app again and writes such an `@` as `%40`.
- **AC5** WHEN the LLM model for a stage is changed, THEN the next stage uses it and `usage_ledger.model` reflects the change.
- **AC6** WHEN `cli.py rotate-key` runs with a new key, THEN all integration secrets and webhook secrets are re-encrypted in one transaction and remain readable. The command takes the keys only from the configured list, needs two different keys, encrypts with the first one, and exits with an error when values are stored and none needed an earlier key. WHEN `macy encrypt-credentials` runs, THEN each credential found in `settings` moves to `secrets`, one transaction per row. The command prints field names only, and an `integration.credentials_encrypted` event holds the port, the plugin and the field names. A row that it cannot change is reported and the exit code is 1. A value in a credential-like setting that is not a `SecretStr` is reported in the same way, also by `--check`. So is an address with a user name or a password, unless the setting is a `SecretStr`. `--check` changes nothing. Without `APP_ENCRYPTION_KEY` the command says so one time and ends with exit code 1. In Pocket the command reads the stored key and never creates one.
- **AC7** WHEN a URL setting points to a private or metadata IP, THEN saving or testing is refused (`safe_http`). An AI app address with `@` in its path or query is refused too, because the text before it can be a password. An address with a user name or a password is refused, under any setting name. `services` shows a stored one without them, or `hidden address`. A save refuses that text as a value. The error names the setting, says what to correct and does not repeat the address.
- **AC8** WHEN a workspace inherits a port from a parent, THEN runs and Test connection use the parent's app at read time. The workspace's own key wins. Secrets are never copied, and spend stays with the child (`ADR-046`).
- **AC9** WHEN a user is not `owner`/`admin` of both workspaces, THEN the link is refused. A stored link stops working when its creator loses that role in the parent. `publisher` and `analytics_source` are never inherited.
- **AC10 (`M18-06` S5, `ADR-047`, #134)** WHEN an `owner` or `admin` saves the optional port `llm_local` (Studio, API or `integrations set --port llm_local`), THEN only `ollama` and `openai_compat` are accepted, and the base URL must resolve only to loopback, RFC 1918 or IPv6 ULA addresses (`require_local_llm_url`): public hosts such as `https://api.openai.com/v1`, link-local and metadata addresses and unresolved names are refused. The error names the host. For a link-local or metadata address in the URL, it names only the setting. The app must be free (`unit_cost_usd` 0), and a LAN (non-loopback) host needs **Free on a private (LAN) address**; otherwise the save is refused. The pinned transport re-checks the addresses on every connect, so a name that later resolves to a public address is refused. An `editor` gets `PERMISSION_DENIED` and nothing changes. `llm_local` is per workspace and is never inherited. The check runs again when a Send to AI action builds the adapter, so an `OLLAMA_BASE_URL` default on a public host fails before any call.
- **AC11 (#278)** WHEN an app link is set or cleared, THEN the child workspace's event holds the previous parent of each port. When a port moves to another parent, the previous parent's log records that it no longer lends that port (#288).
- **AC12 (#299)** WHEN `rotate-key` finds a row that no current key decrypts, THEN it names an app by workspace and port and a webhook by its id, rotates the other rows, and exits with a non-zero code.
- **AC13** WHEN an admin saves an app, THEN the `settings.changed` event shows addresses as scheme, host and port, and masks sensitive values. `settings_changed` lists the settings that changed.

## Data
`workspace_integrations`, `workspace_integration_links`

## Interfaces
- `plugin_config(workspace_id, port)`
- `services.save_integration()`
- `services.test_integration()`
- `services.set_integration_parent()`, `services.clear_integration_parent()`
- `macy integrations inherit --workspace X --from Y [--port P] [--replace-own]` / `--clear`
- plugin `Settings` + `healthcheck()`

## Tests
| Seam | Test | E2E |
|---|---|---|
| services | Encryption round-trip; secrets absent from returned objects and logs (caplog) | — |
| plugins | Contract suite per port (fake + real plugins, recorded) | — |
| UI | Configure OpenRouter, TinyFish, Brave and `http_webhook`; Test connection | **J8** |
| services, CLI, API | Inheritance order, isolation, inherited Test connection, ledger per child (`tests/test_m18_05_integration_inheritance.py`) | — |

## Dependencies
F01, M0-06
