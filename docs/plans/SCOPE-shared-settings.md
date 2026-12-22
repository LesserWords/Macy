# Scope: Shared Settings Across Workspaces in Studio

**Status:** Proposal, not scheduled. Waits for the owner's answers in [section 7](#7-open-questions-for-the-owner) · **Date:** 2026-12-22 · **Code read at:** `a9e0392`

> **Reference:** [ADR-009](../adr/ADR-009-multi-workspace-foundations.md) (isolation) · [ADR-016](../adr/ADR-016-spend-control.md) (spend) · [ADR-029](../adr/ADR-029-capability-plugins-and-switchboard.md) and [ADR-042](../adr/ADR-042-capability-enforcement-in-services.md) (capabilities) · [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md) (roles, invites) · [ADR-044](../adr/ADR-044-open-design-system-design-md.md) (reading-first) · [ADR-046](../adr/ADR-046-integration-inheritance.md) (app inheritance) · [F01](../features/F01-access-and-workspaces.md) · [F17](../features/F17-spend-control.md) · [`web/DESIGN.md`](../../web/DESIGN.md) · [Delivery Plan](README.md)

This document scopes one screen for an admin who runs several workspaces, for example one per brand. It decides nothing. No code, issue, or ADR follows until the owner answers section 7.

## Quick Summary

- **Problem:** An admin opens each workspace in turn to read or change a setting. Only connected apps can cross workspaces today (`ADR-046`).
- **Recommendation:** Build a read-only overview first (option A). Add a narrow copy action later (part of option B). Do not build options C or D.
- **First slice:** One web screen over three existing `GET` routes. It needs no migration, no new service, and no new permission.
- **Team access:** Make it a separate slice. It writes memberships, so it needs its own threat model.
- **No build needed:** One model key for all workspaces already works through **Use apps from** (`ADR-046`).

```mermaid
flowchart TD
    S["A setting in one workspace"] --> Q1{"Does it carry brand content\nor a brand destination?"}
    Q1 -- "Yes: brand, sources, posts,\nwebhooks, publisher" --> Own["Stays per workspace\n(overview shows a count or a state)"]
    Q1 -- "No" --> Q2{"Is it a secret or an app?"}
    Q2 -- "Yes, on an ADR-046 port" --> Link["Inherit by link\n(exists today)"]
    Q2 -- "No" --> Q3{"Does it change who can act\nor what can run?"}
    Q3 -- "Yes: team, features" --> Act["View across workspaces.\nWrite one workspace at a time,\neach with its own check"]
    Q3 -- "No: caps, schedule,\nresearch strategy" --> Copy["View across workspaces.\nCopy by value later"]
```

---

## 1. Inventory: What an Admin Sets per Workspace Today

Line numbers refer to `a9e0392`. Unless a row gives a path, services are in `engine/services.py`, routes in `engine/api/routes_admin.py`, tables in `db/schema.sql`, and screens in `web/src/pages/settings/`.

`web/src/App.tsx:617` builds the Settings tiles. Only an admin sees Settings (`web/src/components/AppShell.tsx:67`). `ACTION_ROLES` gives every write below to `admin` only (`engine/services.py:214`).

| Setting | Stored in | Service | Write route | Screen |
|---|---|---|---|---|
| **Campaign:** language, market, posts per week | `campaigns` (`:128`) | `save_campaign` (`:2159`) | `PUT /admin/campaign` (`:197`) | `CampaignSettings.tsx:173`, `:196` |
| **Schedule** | `campaigns.schedule_cron` (`:135`), read in `workspaces.timezone` (`:660`; `engine/scheduler.py:81`) | `save_campaign` | Same | `CampaignSettings.tsx:147` |
| **Spend caps** | `campaigns.monthly_cap_usd`, `run_cap_usd` (`:136`) | `save_campaign`, `_validate_spend_caps` (`:2079`) | Same | `CampaignSettings.tsx:177` |
| **Strategy and research:** scoring preset, themes, depth, widening, image briefs, source limit, CTA limits | `campaigns.config`, contract `CampaignConfig` (`engine/contracts.py:137`) | `save_campaign` | Same | `CampaignSettings.tsx:185`, `:210`, `:241` |
| **Brand** | `brand_profiles`, one row per version (`:87`) | `save_brand` (`:2345`), `import_brand_fixture_yaml` (`:2424`) | `PUT /admin/brand` (`:231`), `POST /admin/brand/yaml` (`:243`) | `BrandSettings.tsx:36` |
| **Sources** | `sources` (`:491`); `workspace_id` is `NULL` for shared industry-pack sources (`F04`) | `save_source` (`:2695`), `set_source_enabled` (`:2801`) | `POST /admin/sources` (`:288`), `PUT .../enabled` (`:313`) | `SourcesSettings.tsx:47` |
| **Connected apps** | `workspace_integrations` (`:634`), secrets encrypted (`ADR-008`) | `save_integration` (`:3461`), `apply_integration_preset` (`:3733`) | `PUT /admin/integrations/{port}` (`:388`), `POST .../preset` (`:406`) | `ConnectedApps.tsx:259` |
| **App links to a parent** | `workspace_integration_links` (`:1970`) | `set_integration_parent` (`:3582`), `clear_integration_parent` (`:3674`) | `POST .../inherit` (`:420`), `.../inherit/clear` (`:435`) | `ConnectedApps.tsx:222` |
| **Webhooks** | `webhook_subscriptions` (`:614`) | `save_subscription` (`:7672`), `delete_subscription` (`:7777`) | `POST /admin/webhooks` (`:492`), `DELETE` (`:509`) | `Webhooks.tsx:45` |
| **Features** | `workspaces.config`, key `enabled_capabilities` (`:662`) | `set_enabled_capabilities` (`:10122`) | `PUT /admin/capabilities` (`:56`) | `web/src/pages/Settings.tsx:38` |
| **Published posts** | `publications` (`:359`) | `import_sitemap` (`:7923`) | `POST /admin/publications/import-sitemap` (`:565`) | `PublishedPosts.tsx:25` |
| **Team** | `memberships` (`:314`) | `set_workspace_member_role` (`:774`), `remove_workspace_member` (`:867`) | `PUT /admin/members/{id}/role` (`:108`), `DELETE` (`:124`) | `web/src/pages/Settings.tsx:68` |
| **Invites** | `workspace_invites` (`:1848`) | `create_workspace_invite` (`:972`), `revoke_workspace_invite` (`:1062`) | `POST /admin/invites` (`:80`), `DELETE` (`:95`) | `web/src/pages/Settings.tsx:99` |

**Settings with no Studio control.** They stay out of scope, but a copy action must not move them by accident:

- `CampaignConfig.goal` and `pillars` (`engine/contracts.py:141`, `:146`). Studio keeps their saved values (`CampaignSettings.tsx:276`).
- `campaigns.status` (`db/schema.sql:140`).
- Workspace name, industry pack, and time zone (`db/schema.sql:658`–`660`). First-boot setup or `macy create-workspace` sets them (`engine/cli.py:922`).
- `url_monitors` (`db/schema.sql:524`).

**Audit gap.** Campaign, brand, source, and app writes emit `settings.changed` with before and after values (`engine/services.py:2297`, `:2397`, `:2781`, `:3549`). Four writes do less:

| Write | What the audit log lacks |
|---|---|
| Save or delete a webhook (`engine/services.py:7701`, `:7777`) | Any event |
| Import a sitemap (`engine/services.py:7977`) | Any event |
| Change features (`engine/services.py:10110`) | The value before the change |
| Set or clear an app link (`engine/services.py:3708`) | The previous parent |

---

## 2. Verdict per Setting

**View** means the overview shows it. **Copy** means Macy writes the value into the target workspace once, with no lasting link. **Inherit** means the target reads the parent's value each time.

| Setting | Verdict | Reason | Rule it protects |
|---|---|---|---|
| Language, market | Stays per workspace; view | They define the brand's audience. | `ADR-009` item 2 |
| Posts per week, schedule | View; copy later | They are plain numbers and times with no brand content. The time zone stays with each workspace. | `ADR-009` item 3 |
| Spend caps | View; copy later; never inherit | Each cap must be a choice for that workspace. An inherited cap lets one edit raise several budgets. | `ADR-016`: required per campaign, no default |
| Strategy and research | View; copy later, by named field | The scoring preset, depth, and limits are method, not content. A copy of the whole `config` would also move `pillars`, and this document treats those as brand topics. | `ADR-009` item 2: campaign settings live per workspace |
| Brand | Stays per workspace; view "set" or "not set" | Voice and banned claims are the brand. YAML export and import already cover a deliberate reuse (`ADR-034`). | `ADR-009` item 2 |
| Sources | Stays per workspace; view the count | Sources decide what a brand reads and cites. Shared pack sources already give a common base. | `ADR-009` item 2 |
| Apps on `llm`, `news_search`, `extractor`, `keyword_provider`, `feed_source` | Inherit (exists); view health and parent | The link never copies or returns the key. Spend stays with the child. | `ADR-046` items 1–5, `ADR-016` |
| Apps on `publisher`, `analytics_source` | Stays per workspace; view health | A wrong link would publish to, or read from, another brand's site. | `ADR-046` item 1 |
| App on `llm_local` | Stays per workspace; view health | It is not an inheritable port (`engine/integrations/config.py:70`). | `ADR-046` item 1 |
| Webhooks | Stays per workspace; view the count | Events carry the brand's work. Each webhook has its own signing secret, shown once ([F06](../features/F06-webhooks.md)). | `ADR-009` |
| Features | View; change one workspace at a time | `team-collab` changes who can approve. `remote-mcp` opens token access. A bulk switch hides both effects. | `ADR-037` item 2, `ADR-042` |
| Published posts | Stays per workspace; view the count | The list stops repeated ideas for one site. Another brand's posts would block valid ideas. | `ADR-009` |
| Team and invites | View; grant across workspaces in its own slice | A person can hold a different role in each workspace. | `ADR-037` items 1, 4, 5 |

---

## 3. Options for the Screen

| Option | Complexity | Fit |
|---|---|---|
| **A. Read-only overview** of the workspaces a member administers: caps, spend, schedule, app health, pending gates (recommended) | Low | High. It answers "which workspace needs me?" and follows the reading-first rule (`ADR-044`). |
| **B. Overview plus copy:** "copy from" or "apply to selected workspaces" per section | Medium | Good for caps, schedule, and research strategy. Poor for the other sections (section 2). |
| **C. Inheritance beyond apps:** a child reads caps, strategy, or features from a parent | High | Poor. A copy gives the same saving without a live dependency. `ADR-034` already refused live parent and child workspace links for brands (its option B). |
| **D. Organisation level** above workspaces, with its own members, policies, and defaults | Very high | Poor now. It fits an agency with many customers, not one owner with a small team. |

| Option | Data model | Action policy | Audit log | Main risks |
|---|---|---|---|---|
| **A** | None | None. Each read calls an existing service, which checks membership in that workspace. | None. Reads emit no event today. | Screen shows a workspace the member does not administer. Numbers look live but app health is the last test. |
| **B** | None | Admin in the source and in each target, as `ADR-046` does. Each target write runs the existing service check. | One `settings.changed` per target, with the source workspace ID. Close the webhook gap first if webhooks ever join. | One click raises several budgets. A partial failure leaves workspaces different. A wide copy moves topics. |
| **C** | A link table per setting group, and a resolver at read time | Admin in parent and child, plus a parent-side revoke that `ADR-046` still lacks | Events in parent and child, plus the effective value of each run | A parent edit changes runs, spend, or approvals in every child. Each reader of `campaigns` must use the resolver. |
| **D** | `organisations`, organisation members, `workspaces.organisation_id`, a default for each setting, and a backfill | A second role layer above `ACTION_ROLES`, with rules for conflicts | An organisation log, because `events.workspace_id` is `NOT NULL` (`db/schema.sql:232`) | It weakens the `ADR-009` boundary in one step. `ADR-037` already refused always-on organisation screens (its option C). |

**ADR need.** Option A changes no decision, so it needs an OpenSpec change but no ADR. Options B, C, and D each need a new ADR before any code.

---

## 4. Team Across Workspaces

Today each invite names one workspace and one role. A person who joins seven workspaces needs seven invites and accepts each one.

| Way | How it works | Cost | Limit |
|---|---|---|---|
| **T1. Many invites in one step** | Studio calls `create_workspace_invite` once per selected workspace. | Low; no migration | The person receives and accepts one link per workspace. |
| **T2. One link, many workspaces** | One token opens a set of workspace and role pairs. | Medium; new table, because one invite row holds one workspace and `token_hash` is unique (`db/schema.sql:1849`, `:1853`) | Redemption is a trust boundary. It needs new abuse tests (`H1-01`). |
| **T3. Invite once, then grant** (recommended) | The person accepts one normal invite. The admin then picks more workspaces and a role for each one. | Low; no migration, no new service | The admin must wait for the first accept. |

T3 works with existing code. `set_workspace_member_role` creates a membership when the person has none (`engine/services.py:741`–`756`). It also checks the admin role and the `team-collab` capability in each target (`engine/capabilities/builtins.py:164`). Each grant writes `membership.role_updated` in that workspace.

**T3 rules for the build:**

- Show the current role in each workspace, and send only the rows that the admin changed. The same service lowers a role without a warning.
- Mark a workspace where `team-collab` is off as "not available". Do not switch the capability on.
- Send one request per workspace, and show one result per workspace. The service refuses to demote or remove the last admin.
- Include **Remove** for each workspace. When a person leaves the team, all their access must be visible in one place.

**ADR need.** T3 adds a membership with no accept step in that workspace. `ADR-037` item 4 describes joining through an invite. The service allows T3 today, but no ADR records it. Amend `ADR-037` in the same slice, after the owner answers question 4.

**Verdict:** Make team access its own slice. The overview can link to it. Overview reads data; this slice grants access, so its PR needs a threat model and `/security-review`.

---

## 5. Recommendation

1. **Slice 1: read-only overview** (option A). Section 6 defines it.
2. **Slice 2: team access** with T3 and a short `ADR-037` amendment.
3. **Slice 3: copy by value** for caps, schedule, and research strategy (part of option B). Write its ADR first. Build it only if the overview shows that values drift.
4. **Refuse C and D for now.** Reopen D when Macy serves a second organisation on one install.

**Do this today, with no build.** Put the model key in one workspace. In each other workspace, open **Settings › Connected apps** and choose **Use apps from**. Three facts matter:

- An own key always wins over the link (`ADR-046` item 2). To drop the old copy, tick the option that replaces the workspace's own apps.
- That option deletes this workspace's own app on every inheritable port that the parent has (`engine/services.py:3653`–`3659`). To link one port only, run `macy integrations inherit --port` (`engine/cli.py:887`).
- Spend and caps stay with each workspace, but the provider bill combines.

**Close one gap before a second person becomes admin of a child workspace.**
A parent admin has no direct way to end a link. They can only remove the admin role of the person who made it, and not when that person is the only owner. `ADR-046` (Consequences) already names a parent-side revoke as a follow-up.

---

## 6. Smallest First Slice: The Overview

**What the admin sees.** One card per workspace they administer. Each card shows:

| Card line | Existing source |
|---|---|
| Name | `GET /auth/me` (`engine/api/routes_auth.py:107`) |
| Spend this month, monthly cap, run cap | `GET /home` (`engine/api/routes_editorial.py:77`), from `get_workspace_status` (`engine/services.py:494`) |
| Ideas and drafts that wait for a decision | Same |
| Latest run and its status | Same |
| Posts per week and schedule | `GET /campaign` (`engine/api/routes_admin.py:166`) |
| Apps: passed, failed, or untested, and the parent workspace | `GET /integrations` (`engine/api/routes_admin.py:374`) |

Above the cards, one line shows the total spend and the total of the monthly caps. Studio computes this total from the cards. The line names how many workspaces it leaves out, because a card failed or has no campaign.

**How it behaves:**

- It shows only when the member administers two or more workspaces. Solo Pocket sees no change.
- It uses the workspace list from `GET /auth/me`, filtered to `admin`. Each request still passes the server's own membership check.
- A card click opens that workspace. A click on a line opens the matching Settings tile or the Desk.
- The card reads `monthly_spend_usd`, the field that `GET /home` returns (`engine/services.py:532`). Studio Home reads `monthly_spent_usd` (`web/src/App.tsx:854`), so Home shows zero spend. Fix Home first or in this slice.
- One failed request marks one card as "could not load". The other cards stay.
- When `editorial-pipeline` is off, the card marks the campaign and ideas lines as "feature off". Studio has no screen to open for them. The drafts line stays, because Draft Studio works without that capability. `GET /home` returns `enabled_capabilities`.
- Each app state shows its test date when there is one, because the state is the last test and not a live check. An app with a missing key shows as failed, even when nobody tested it.
- `GET /home` takes caps from the first active campaign (`engine/budget.py:46`). `GET /campaign` returns the newest campaign (`engine/services.py:2155`). `GET /auth/me` returns the `campaign_id` of the first one. When the two IDs differ, the card shows no posts per week and no schedule.
- Each status carries a word, not only a colour (`web/DESIGN.md`).

**Size.** Web only: one page, one route, one navigation entry, and strings in `pt-BR` and `en-US`. Seven workspaces cost 21 small requests per visit. Replace them with one combined route only if the screen is slow in use.

**Order.** Start after [issue #274](https://github.com/LesserWords/Macy/issues/274) merges. That issue changes the same shell files and adds the workspace colour that these cards can use.

**Left out of slice 1:**

- Every write, copy, and bulk action, and team access.
- Live app tests and new spend alerts.
- Counts for webhooks, sources, and posts.
- Charts and history.
- Workspaces where the member is only `editor` or `viewer`.

**Checks for the build:**

- [ ] An admin of two workspaces sees two cards. Each value equals the value inside that workspace.
- [ ] A member who is `admin` in one workspace and `editor` in another sees no overview.
- [ ] A person with no membership in a workspace gets `403` from each of the three reads (existing service rule).
- [ ] A workspace with `editorial-pipeline` off shows "feature off" and no dead link.
- [ ] A failed card and a workspace with no campaign are both counted as left out of the total.
- [ ] `axe-core` finds zero serious or critical violations, and the `J-STUDIO` journey opens the screen.

---

## 7. Open Questions for the Owner

| # | Question | Recommended answer |
|---|---|---|
| 1 | Is a read-only overview enough for the first slice? | Yes. |
| 2 | Does the overview show only workspaces where the member is admin? | Yes. |
| 3 | Which slice comes first: overview or team access? | Overview. One invite per workspace works today and happens once per person. |
| 4 | May an admin add an existing teammate to another workspace without a second accept step? | Yes, with one audit event per workspace. |
| 5 | Which settings may a later copy action move? | Caps, schedule, and research strategy only. |
| 6 | Must each workspace keep its own spend cap, with no shared pool? | Yes. The overview shows the total. |
| 7 | Do you want one model key for all workspaces now, through **Use apps from**? | Yes. Choose one parent workspace that only you administer. |
| 8 | Must a parent admin be able to end an app link before the team gets admin roles? | Yes. File it as its own small slice. |
| 9 | Will this install serve a second organisation in the next six months? | No. Keep option D closed. |
