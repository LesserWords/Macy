# F04 — Trusted source management

**Status:** Done · **Milestone:** M1 · **Plan items:** M1-05, M1-12 · **ADRs:** 003, 022 · **OpenSpec capability:** `sources`

## User story
As an owner, I manage the list of trusted sources (add, edit, disable) with their tier, role and fetch mode, so research uses what I trust.

## Scope
- In:
  - Sources screen;
  - one-time seed of the 18 pack sources (`workspace_id NULL`);
  - private sources for the workspace;
  - validation;
  - seed verification run.
- Out: automatic source discovery, per-campaign source lists.

## Acceptance criteria
- **AC1** WHEN the owner adds a `feed` source, THEN the feed URL is fetched once through `safe_http` and must parse, or saving fails with the reason.
- **AC2** WHEN a `site_search` source is added without a domain, THEN saving fails.
- **AC3** WHEN tier or role is missing, THEN saving fails. The role descriptions are shown in the UI.
- **AC4** WHEN a source is disabled, THEN the next run doesn't fetch it (asserted in J3). For a shared pack source, see AC12.
- **AC5** WHEN the seed runs, THEN all 18 sources from PRD §5.8 exist with the specified tier, role, locale and fetch mode.
- **AC6** WHEN the seed verification runs over the last 30 days, THEN each source either returns at least one dated record or is reclassified or disabled, with a note recorded.
- **AC7** WHEN two sources share a domain within a workspace, or as shared sources of one pack, THEN the second is rejected. Two packs can each have a shared source for one domain (#316).
- **AC8 (`M18-06` S16, #145)** WHEN an admin chooses **Check all** on Sources, THEN each listed source is checked over the last 30 days with the workspace's own feed and news search apps and gets a status (`ok`, `no_records`, `disabled`, `error`). A switched-off source is not fetched; with no news search app, site-search sources report an error and no environment key is used.
- **AC9 (#277)** WHEN an admin edits a source and sends no `topics`, THEN the stored topics stay. An empty list clears them.
- **AC10 (#284)** WHEN an admin edits a source and sends no `enabled`, THEN the source stays on or off as before. A new source is on. A switched-off source is saved without a feed fetch; the next run fetches it after it is on again. An edit reads the kept values from the locked stored row, so a change made during the edit stays (#287). A switch on or off also reads the locked row, so an edit made during the switch stays (#317).
- **AC11** WHEN an admin adds, edits or switches a source, THEN the `settings.changed` event holds only the scheme, host and port of `url` and `feed_url`. `url_changed` and `feed_url_changed` say whether each stored value changed. A URL that does not parse, or has an `@` after its host, shows as `hidden address`. A failed feed is named by its host only. The log, the run error and the `run.failed` event also name the source domain. A refused save names at most the scheme, host and port of an address.
- **AC12** WHEN an admin switches a shared pack source on or off, THEN the choice applies to that workspace only: its Settings list, runs, new evidence searches for briefs and **Check all**. Documents that Macy already collected stay available as evidence. The shared row and other workspaces do not change. A new seed keeps the choice. A shared source of another pack is not found. Two switches of one source in one workspace wait for each other, so each event shows the value that it replaced.
- **AC13** WHEN an admin sends any other edit of a shared pack source, THEN the API answers `403 PERMISSION_DENIED`, says that the source is shared, and the row does not change. Studio shows the source without **Edit** and gives the reason.

## Data
`sources`, `workspace_source_overrides`

## Interfaces
- `services.save_source()`
- `services.set_source_enabled()` and `PUT /api/v1/admin/sources/{source_id}/enabled` (admin)
- `services.list_sources()`
- `services.verify_workspace_sources()` and `POST /api/v1/admin/sources/verify` (admin)
- `cli.py seed-sources`
- `cli.py verify-sources`

## Tests
| Seam | Test | E2E |
|---|---|---|
| services | Validation matrix; feed fetch uses `safe_http` (fake) | — |
| services | Shared source: switch and refused edit (`tests/test_shared_source_override.py`) | `test_j_studio_m18_06_brand_fields_and_check_all`, the switch only |
| plugins | Feed parse via recorded fixtures | — |
| UI | Add a real feed source; disable another | **J2** |

## Dependencies
F01, M0-08 (`safe_http`), M1-07 (`rss` plugin, for validation)
