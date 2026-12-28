# Scope: Manual Entry and Bulk Import at Any Pipeline Stage

**Status:** Proposal, not scheduled. Waits for the owner's answers in [section 2](#2-questions-for-the-owner) · **Date:** 2026-12-22 · **Issue:** [#280](https://github.com/LesserWords/Macy/issues/280) · **Code read at:** `5546184`

> **Reference:** [ADR-013](../adr/ADR-013-auth-and-approver.md) and [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md) (gates, roles) · [ADR-016](../adr/ADR-016-spend-control.md) (spend) · [ADR-024](../adr/ADR-024-retention-and-privacy.md) (retention) · [ADR-034](../adr/ADR-034-white-label-brand-composition-and-persona-adaptation.md) (draft import) · [ADR-035](../adr/ADR-035-configurable-theme-pool-and-research-depth.md) (theme pool) · [ADR-047](../adr/ADR-047-send-to-ai-proposals-and-targets.md) (proposals) · [F08](../features/F08-dedup-and-content-inventory.md) · [F10](../features/F10-topic-approval-gate.md) · [F12](../features/F12-editorial-brief.md) · [F14](../features/F14-quality-evaluation.md) · [`web/DESIGN.md`](../../web/DESIGN.md) · [Delivery Plan](README.md)

This document scopes how a person or an AI client adds items to a pipeline stage without a run. It decides nothing. No code, issue, or ADR follows until the owner answers section 2.

## Quick Summary

- **Problem:** Most work enters Macy through a run. A person cannot add an idea of their own in Studio. No Studio screen takes a list, except published posts through a sitemap.
- **Main finding:** An idea cannot go straight into the `opportunities` table. The next run expires it, Gate 1 shows one run at a time, and the table demands a score and a research record.
- **Recommendation:** Keep imported items in a separate waiting table until a person decides each one. Start with ideas (option B).
- **First slice:** One **Add ideas** form on Content Ideas. It takes one idea or a pasted list of up to 100. It calls no model and reads no file.
- **The issue's suggestion holds,** with three changes: no file upload yet, no score before a person looks, and no write to `opportunities` before approval.

```mermaid
flowchart TD
    P["Paste a list or pick a file"] --> M["Match columns"]
    M --> V["Check each row, no model call:\nshape, duplicates, links"]
    V --> W["Waiting table:\nvalidated or failed"]
    W --> Q{"A person decides\neach item"}
    Q -- "Skip" --> R["Skipped: the purge clears the row,\nkeeps the title, then deletes it"]
    W -- "Remove this import" --> X["Removed: says nothing\nabout the story"]
    Q -- "Approve an idea (Gate 1)" --> B["Run, record, idea, then brief\n(existing services)"]
    Q -- "Accept a draft (later slice)" --> E["Existing draft import\nand evaluation"]
    E --> G["Your review (Gate 2)"]
    B --> G
    G -- "Approve" --> Pub["Publish"]
```

## 1. Recommended First Slice

| Option | Value | Cost | Main limit |
|---|---|---|---|
| **A. List of published posts** (CSV) | Low. A sitemap covers most sites. | Lowest. `create_publication` already merges by URL (`engine/db.py:3540`). | Tests the form, but not the gates |
| **B. Add ideas:** one, or a pasted list (recommended) | High. It fills the gap that users meet first, and costs nothing until approval. | Medium. Needs the waiting table and an ADR. | No score at first |
| **C. Many drafts at once** | High for a move from another tool | High. Needs a file route, G1 (section 6.2), a Gate 1 rule, and body duplicates. | Each draft needs a full human review |

**Recommendation: B.** An idea holds no published claim. The checks for posts and skipped stories exist and cost nothing. B also builds the waiting table, the states, and the form that every later stage reuses.

**The test of the issue's suggestion.** The issue proposes "add an idea by hand" plus "import an idea list". The two are one feature: both meet the five obstacles in section 5, and one row is a list of one. File upload is a separate cost, because the API has no upload route today. A pasted column from a spreadsheet covers the need for now.

### 1.1 How B works

1. An editor opens **Add ideas** and pastes one title per line, or rows with a header.
2. With more than one campaign, the form shows the campaign. The editor can change it.
3. Macy runs the free checks and shows the preview.
4. **Confirm** stores good rows as `validated` and bad rows as `failed`, with the reason.
5. Content Ideas shows them in their own group, "Added by you or your team", below the ideas of the run. Each card says "Imported" and "Not scored".
6. The Gate 1 approver approves or skips each one, with the same buttons and shortcuts.
7. On approval, one transaction does all of this:
   - It moves the item from `validated` to `accepted` with a guarded update. If the item is no longer `validated`, the click gets a conflict and nothing else happens.
   - It creates a completed run with trigger `import`, a document, a record, and the idea, all on the campaign of the batch.
   - It calls `decide_topic` (`engine/services.py:4914`).
8. After the commit, the brief starts as today, with the evidence rule of section 6.2.
9. On skip, a small new service checks the same approver rule, applies the same guard, and writes an event. The item becomes `skipped`. `decide_topic` cannot do this, because it needs a row in `opportunities`.

**Remove this import** withdraws one import. The person who added it and the approver may use it. It moves only items in `imported`, `validated`, or `failed` to `removed`, with the same guard. A removal is not a skip: it says nothing about the story.

**Skip the rest** keeps its meaning: it covers the ideas of the run, never the added group.

### 1.2 Consequences to accept or change

- **Campaign.** The approver rule, language, run cap, and run all depend on the campaign. The batch stores `campaign_id`. The default is the primary campaign, which spend already uses (`engine/budget.py:46`). The import passes the campaign of the batch to every step; it never infers one.
- **Runs.** Each approved idea gets its own run. The approval limit per run then never stops it (question 5). Each idea also gets its own run cap, and the monthly cap covers them all.
- **Score.** The idea row stores `total` 0, because the column is required. Screens show "Not scored" for an idea without a score, and never the number. When a later slice scores the item first, approval copies that score to the idea.
- **Decision event.** The payload of `topic.decided` has fixed keys (`engine/services.py:4899`). `decide_topic` needs a small extension: an optional origin that adds `source: import` and leaves `total` empty when the idea has no score.
- **Links.** A `source_url` is a link for the approver. On approval, Macy copies it into the research record, so the purge does not lose it. The document gets its own generated address, so an imported idea never shares a document with fetched research. Macy does not fetch the link in this slice. A later slice that fetches it must keep the person's title and keywords.
- **Waiting count.** The Gate 1 count reads `opportunities` only (`engine/services.py:524`, `:547`). Leave that number as it is, and add a second one: "3 ideas to decide · 45 added ideas waiting".
- **Expiry.** Waiting ideas do not expire with a run. The 90-day purge removes them.

**Left out of B:** file upload, column matching beyond equal names, scoring, CLI and MCP entry, and every other stage.

### 1.3 Size and order

An estimate, without tests. Two PRs would exceed the limit of ~400 lines, so plan three:

| PR | Content | Files | Lines |
|---|---|---|---|
| 1. Store and check | Table, states, checks, purge, anonymisation | Migration (table, run trigger, fetch status), `db/schema.sql`, `engine/db.py`, new `engine/imports.py` | ~350 |
| 2. Decide | Approve, skip, remove, evidence rule, latest-run readers | `engine/services.py`, `engine/imports.py`, `engine/strategy/brief.py`, `engine/capabilities/builtins.py`, routes in `engine/api/routes_editorial.py` | ~350 |
| 3. Screen | Form, preview, group, labels, counts | New import form, `ContentIdeas.tsx`, `App.tsx`, Runs label, both locale files | ~350 |

**ADR need.** B needs a new ADR: the waiting table, the states, the `import` trigger, and Gate 1 for imported ideas. It also needs new rows in `ADR-024`, an update to `F10`, and an OpenSpec change.

**Order after B:** score on request; the same form for sources and posts, with file upload; drafts with G1 and G2; briefs last. Skip a separate keyword list, because the `keywords` column covers it. For research, an AI client already has a way in; add a form only if people ask.

### 1.4 Risks

| Risk | Answer |
|---|---|
| A large list hides the ideas that Macy found | Separate group, count first, limit of 100 rows and 500 waiting |
| Imported items look checked | "Imported" and "Not scored" on each card; the same origin in the audit log |
| The waiting table becomes a second pipeline | It holds only the six states of section 5.1. Every accepted item uses the existing services. |
| Skipped imported ideas come back in a later run | The skipped-story check also reads `skipped` items. It never reads `failed` or `removed` items, so a bad row cannot hide a good story. |

### 1.5 Checks for the build

- [ ] A pasted idea is still visible after a new run starts.
- [ ] The ideas of the weekly run stay visible after an import.
- [ ] A list of 100 with 5 bad rows stores 95 as `validated`, and 5 as `failed` with their reasons.
- [ ] A later run avoids the title of a `skipped` item. It can still propose the title of a `failed` or `removed` item.
- [ ] Two connections approve one item at the same time: one run, one idea, one brief, and one conflict. The same test for skip, for approve against skip, and for approve against remove.
- [ ] With no evidence, approval makes no model call for the brief, and the screen shows the "No sources found" text.
- [ ] A hand-written idea never appears in its own brief's evidence, and its keywords reach the brief.
- [ ] A failed weekly run can still be re-run after a person approves an imported idea.
- [ ] More ideas than `articles_per_week` can be approved from one list.
- [ ] Two ideas with the same `source_url` can both be approved.
- [ ] In a workspace with two campaigns, the run, the approver rule, and the language come from the campaign of the batch.
- [ ] A viewer cannot add. With `team-collab` off, an editor can add and can remove their own import, but cannot approve or skip.
- [ ] **Remove this import** leaves accepted and skipped items unchanged.
- [ ] An import makes no model call and writes no `usage_ledger` row.
- [ ] The purge follows section 6.5, and `anonymise-user` clears the notes that the user wrote.
- [ ] No member of another workspace can read, decide, or remove a waiting item.

---

## 2. Questions for the Owner

| # | Question | Recommended answer |
|---|---|---|
| 1 | Is "Add ideas" (one or a pasted list) the right first slice? | Yes, option B. |
| 2 | Do imported items wait in their own table until a person accepts each one? | Yes. |
| 3 | Is an imported idea shown without a score, with scoring on request later? | Yes. |
| 4 | With `team-collab` off, may an editor add ideas that only the campaign's creator may approve? | Yes. Adding is not a decision. With it on, an editor can add and approve, as for Macy's own ideas. |
| 5 | May a person approve hand-added ideas beyond the weekly limit (`articles_per_week`)? | Yes. Each one is a deliberate choice, and the monthly cap still protects the budget. |
| 6 | Do similar titles warn, and not block? | Yes. |
| 7 | How long do waiting items stay? | 90 days. Macy keeps the title of a skipped idea for 24 months after the skip, so that it recognises the story. |
| 8 | When several drafts arrive at once, does each one wait for the Gate 1 approver? | Yes. |
| 9 | Is a plain "sources not checked" warning enough for imported drafts at first? | Yes, with a paid check on request. |
| 10 | Must an AI client be able to add to the waiting table in the first slice? | No. It can already ingest and score. Add it second. |
| 11 | Which real list do you want to bring in first? | A list of ideas with a title and, if you have them, keywords. Share only the column names of your file, not its content. |
| 12 | In a workspace with several campaigns, which one gets the added ideas? | The primary campaign, unless the person picks another one in the form. |
| 13 | Who may remove an import that nobody has decided yet? | The person who added it, and the Gate 1 approver. |

---

## 3. Inventory: How Items Enter Each Stage Today

Line numbers refer to `5546184`. Unless a row gives a path, services are in `engine/services.py`, admin routes in `engine/api/routes_admin.py`, other routes in `engine/api/routes_editorial.py`, commands in `engine/cli.py`, and tables in `db/schema.sql`. "Editor" means `admin` or `editor`; `ACTION_ROLES` sets both lists (`:176`, `:215`).

| Stage | Way in | Surface | Role | Checks at entry | Model cost | Lands as |
|---|---|---|---|---|---|---|
| **Sources** | `save_source` (`:2698`) | `POST /admin/sources` (`:307`); `SourcesSettings.tsx` | Admin | Fields, tier, role, locales (`:2591`); an enabled feed is fetched (`:2555`); one row per domain (`db/schema.sql:1002`) | None | Source, on or off |
| | `seed_sources` (`:2890`) | CLI `seed-sources` (`:993`) | Operator | Industry pack file | None | Shared pack source |
| | `autoseed_from_url` (`:10474`) | CLI `init` (`:287`); first-time setup in Studio (`engine/api/routes_auth.py:305`) | Admin | Site is fetched and read | None | Brand, one company source, sitemap posts |
| **Research** | `ingest_external_research` (`:9642`) | MCP `macy_ingest_research_documents` (`engine/mcp/tools_research.py:61`) | Editor | URL safety rules (`:9604`) | None | Document and `extracted` record, on a completed manual run, or on the run the caller names |
| | `run_mcp_research` (`:8728`) for a topic the person gives | MCP `macy_research_topic` (`engine/mcp/tools_research.py:96`) | Editor | Fetch, dates, duplicates; spend caps | Yes | Records on that run |
| **Ideas** | A run scores records (`engine/strategy/score.py:384`) | Studio, CLI, scheduler | Editor | Duplicates, dates, posts, skipped stories | One call per record | `scored` |
| | `score_mcp_topics` (`:8835`) after an ingest | MCP `macy_score_topics` (`engine/mcp/tools_research.py:132`) | Editor | Same scoring step; spend caps (`:8793`) | One call per record | `scored` |
| **Keywords** | Lookup in a run or a brief (`engine/seo.py:145`) | None by hand | – | – | Provider cost only | `keyword_cache` (`db/schema.sql:264`), a shared provider cache, not a place for workspace data |
| **Briefs** | `generate_brief` (`:5066`) | Approve in Studio (`:128`) | Editor | Idea is `approved` (`engine/strategy/brief.py:1023`); brand exists; fact sources exist (`:1111` there) | Yes | Brief, version *n* |
| | `get_or_create_mcp_brief` (`:9338`) | MCP `macy_get_editorial_brief` (`engine/mcp/tools_editorial.py:49`); CLI `brief` (`:1352`) | Editor | Same | Yes, if new | Same |
| **Drafts** | `import_external_draft` (`:9918`) | `POST /drafts/import` (`:694`); `ImportDraft.tsx`; CLI `import-draft` (`:1119`); MCP `macy_import_draft` (`engine/mcp/tools_editorial.py:149`) | Editor | Size, claim sources (`:9818`), deterministic evaluation | None by default in Studio, API, and MCP. The CLI runs the paid rubric unless you pass `--deterministic-only`. | `pass`, `revision`, or `reject` |
| | `adapt_draft_for_workspace` (`:10801`) | Same route with `adapt`; CLI `adapt-draft` (`:1177`); MCP `macy_adapt_draft` (`engine/mcp/tools_editorial.py:418`) | Editor | Same, plus a uniqueness check against the original | One rewrite. The CLI adds the paid rubric, as above. | Same |
| **Published posts** | `import_sitemap` (`:8008`) | `POST /admin/publications/import-sitemap` (`:584`); `PublishedPosts.tsx`; CLI `import-sitemap` (`:1103`) | Admin | URL safety, 5,000 URLs, 120 seconds (`engine/sitemap.py:23`–`26`) | None | `published`, destination `sitemap` |

The pipeline also makes briefs, revisions, and posts from its own earlier items. This document leaves those ways alone.

**Corrections to the table in the issue:**

| Row | What the code shows |
|---|---|
| Sources | A third way in exists: the site address given at first-time setup or `macy init`. |
| Ideas | Two more ways in exist. An AI client can ingest documents or research a topic, and then score the result into Gate 1. |
| Keywords | No workspace has a keyword list that a person can edit. Each brief stores its own keywords (`db/schema.sql:114`). `keyword_cache` is a shared provider cache, not a place for workspace data. |
| Drafts | Studio and the API take pasted Markdown only, up to 200,000 characters (`engine/api/routes_editorial.py:679`). Only the CLI and local MCP read an `.md` or `.pdf` file. |
| Published posts | First-time setup imports the sitemap too. The CLI also reads a local sitemap file. |
| Gate 1 rule | `ADR-013` and `ADR-037` define Gate 1. |

---

## 4. What Each Stage Needs, and What an Import Must Check

| Stage | Minimum the next stage needs | Where a run gets it | Checks the import must add or show as not done |
|---|---|---|---|
| **Sources** | Name, domain, URL, fetch mode, tier, role, locale | The admin or the pack | None. The one service covers both. |
| **Research** | Title, URL, publish date, summary, facts | Fetch and extraction (`engine/research.py:1071`) | Shape and links; the rest shows as not done |
| **Ideas** | Title, angle, funnel stage, confidence, score, and a research record with its document (`db/schema.sql:329`) | Scoring | Posts and skipped stories, as a run checks them (`engine/strategy/score.py:268`). Score, source, and date show as not done. |
| **Keywords** | A primary keyword and up to five seed terms (`engine/strategy/brief.py:816`) | Record payload, then the provider | Volume and difficulty |
| **Briefs** | Topic, audience, primary keyword, angle, CTA goal (`engine/contracts.py:402`); each required fact names a document | One model call over the evidence | Evidence search, keyword lookup, funnel and format rules |
| **Drafts** | Title, slug, meta description, body, CTA, claims with sources | The writer | The import runs the size limits, the claim sources, and the deterministic evaluation. The paid rubric with its review step (`engine/quality/review.py:147`) runs on request. |
| **Published posts** | URL and title | Sitemap or publisher | None |

**A useful fact about keywords.** The brief step already reads `seed_terms` or `keywords` from the idea's research record (`engine/strategy/brief.py:783`). So a keyword column on an imported idea reaches the brief with no new table.

The import screen always says which source checks ran.

---

## 5. Where "Imported, Not Checked" Fits

| Item | Status values today | Fit for "imported, not checked" |
|---|---|---|
| Idea | `scored`, `approved`, `rejected`, `expired` (`db/schema.sql:348`) | **Collides.** See below. |
| Brief | None, only a version number (`db/schema.sql:107`) | **Collides.** A brief is live as soon as it exists. |
| Draft | `draft`, `evaluating`, `pass`, `revision`, `reject`, `approved`, `declined`, `published` (`db/schema.sql:221`) | **Partly fits.** The import evaluates at once, so no unchecked draft stays, unless the evaluation fails. `prompt_version` is `external-import:v1`. The build shows the origin in Studio. |
| Source | On or off | Fits: import as off, then verify. |
| Published post | `pending`, `published`, `failed` (`db/schema.sql:375`) | Needs no such state. The list is a record of facts. |

**Why an idea cannot go straight into `opportunities`:**

1. The next run of the campaign sets every open `scored` idea of earlier runs to `expired` (`engine/db.py:3114`, `engine/pipeline.py:60`). A list pasted on Friday is gone on Monday.
2. Gate 1 shows one run: the newest with open ideas (`engine/services.py:8428`). An import would hide the weekly ideas, or the reverse.
3. The list stops at 30 ideas (`engine/services.py:8452`). A list of 100 shows a third.
4. `total` is required, from 0 to 100. A made-up score sorts and colours the card as if Macy had judged it.
5. Approvals are limited to `articles_per_week` per run (`engine/services.py:4863`). The count never resets, so a list on one run gets at most 20 approvals ever.

### 5.1 Options for the import state

| Option | Complexity | Fit |
|---|---|---|
| **S1. New status values** in each table | Medium | Poor. Every reader of `opportunities` and `drafts` must learn to skip them, and briefs have no status at all. |
| **S2. One waiting table** (`import_batches`, `import_items`), with a batch, a stage, the row, a state, and its errors (recommended) | Medium | Good. Unapproved rows never reach the pipeline, so only a few readers change (section 5.2). `ai_proposals` (`db/schema.sql:1991`) already works this way for AI edits. |
| **S3. No state:** check in the browser, then write | Low | Poor. Nobody can see later what was imported, by whom, or why a row failed. |

**Recommendation: S2.** The states are:

| State | Meaning | Next |
|---|---|---|
| `imported` | Stored, checks not finished. Only slow checks need it, such as a live feed or a PDF. | The checks run |
| `validated` | Passed the free checks. It may carry warnings, such as "similar to a published post". | A person decides |
| `failed` | Failed a check. The reason stays. It says nothing about the story. | Fix and import again, leave, or remove the import |
| `skipped` | The approver decided against it. Only this state feeds the skipped-story check. | The purge |
| `removed` | Withdrawn with its import, from `imported`, `validated`, or `failed` | The purge |
| `accepted` | A person moved it on. It holds the ID of the item it became. | The normal pipeline |

### 5.2 How an imported item stays recognisable

- The run behind it gets a new trigger value, `import`. The allowed values today are `scheduled`, `manual`, and `e2e` (`db/schema.sql:448`).
- Each card, the Runs screen, and the draft sheet show the word "Imported", not only a colour.
- The audit log gets one event per import with counts, one per removal, and the decision event per item with `source: import` (section 1.2).
- Four readers take the newest run of any kind: Studio's "latest run" (`engine/services.py:549`), scoring over MCP without a run ID (`engine/services.py:8790`), the weekly report resource (`engine/services.py:9543`), and the guard that allows a re-run (`engine/services.py:4355`). All must leave out `import` runs.

---

## 6. Rules for Every Import

### 6.1 Gates stay human

| Question | Options | Recommendation and reason |
|---|---|---|
| May an import approve or publish? | Yes, with a tick box; never | **Never.** Approval at Gate 2 sends the draft to the connected publisher at once (`engine/services.py:7311`). It goes live when the publisher's mode is `live`. |
| What does a bulk idea import mean for Gate 1? | (a) The import is the decision. (b) Each idea waits for its own decision. | **(b).** A list of 100 is not 100 decisions, and each approval starts a paid brief. |
| Who may decide? | Anyone who may import; the Gate 1 approver | **The Gate 1 approver,** by the existing rule (`engine/services.py:4779`). With `team-collab` on, that is any admin or editor. With it off, only the campaign's creator decides, and the creator must also be an admin (`:4804`). An editor may still add ideas. |
| What does a bulk draft import mean for Gate 1? | (a) The import is the decision. (b) Each draft waits for its own decision. | **(b).** Each draft in a batch waits for the Gate 1 approver. |
| Is an imported idea scored first, and who pays? | (a) Always. (b) Never. (c) On request, after an estimate. | **(c).** A person who brings an idea already likes it. A score costs one model call each, on this workspace's caps. The scoring step of a run works on researched stories, so hand-written ideas need a direct call to `score_record_with_prompt` (`engine/strategy/score.py:88`). |

### 6.2 Grounding for imported drafts and briefs

| Option | Cost | What the reviewer sees | Fit |
|---|---|---|---|
| **G1. Flag only:** "Macy checked no sources for this draft" | None | A plain warning above the text | Honest and small |
| **G2. Map given links:** match links in the body to known documents | None | Which links Macy knows, and which it does not | Good second step |
| **G3. Find the claims:** a model lists each factual claim, marked "no source" | One call per draft | Marked passages with no source | Good, on request |
| **G4. Evidence search on import** | One claim call, searches, and page reads per draft | A source or "not found" per claim | Costly for a batch |

**Recommendation: G1 always, G2 with it, and G3 or G4 only when a person asks for one draft after an estimate.** Two limits shape this choice:

- `draft_claims` refuses a fact without a document (`db/schema.sql:195`). G3 therefore needs a new claim state, or a list outside that table.
- G3 needs its own service.

A brief import has the same problem: each required fact must name a document. Accept facts without a document only as notes for the writer, never as `required_facts`.

**Ideas are the safest stage for grounding.** An idea holds no published claim. After approval, the brief step runs its own evidence search (`engine/strategy/brief.py:633`). Two rules apply:

- **A hand-written idea is never evidence for its own brief.** The build adds a fetch status, such as `idea_only`, that the evidence step excludes.
- **With no evidence, stop before the model call.** The evidence search needs a search app and an extractor app (`engine/strategy/brief.py:651`). The brief prompt demands facts with real document IDs (`prompts/brief.md:35`). Documents that do not relate to the idea do not count. When no document is left, say: "No sources found. Connect a search app or add a source." The approval stands. The idea stays in the approved list. The build adds a button there to try the brief again.

### 6.3 Duplicates

| Compare with | Existing code to reuse | Result for the row |
|---|---|---|
| Published posts | `find_similar_publication`, title similarity 0.60 (`engine/db.py:3760`) | Warning with the post title |
| Skipped stories and declined drafts | `find_rejected_story_match` (`engine/db.py:5814`), plus `skipped` items | Warning |
| Open and approved ideas, waiting items, open drafts | New query with the same PostgreSQL `similarity` measure and threshold. | Warning |
| Rows in the same file | `trigram_similarity` (`engine/quality/sameness.py:40`) | Second equal title becomes `failed`; a similar title warns. This function measures differently from PostgreSQL, so set its threshold by test. |
| Same URL | `canonicalize_url` (`engine/research.py:108`) | Posts: update the entry. Sources: fail. Ideas: no effect |
| Same draft text | New check: compare a hash of the body. | Fails |

**Warn, do not block, on similarity.** A person can have a reason to return to a topic. The warning covers titles only; the approver judges the topic.

### 6.4 Cost, limits, and roles

- **No model call during an import.** Paid steps are separate buttons, each with an estimate first.
- **Estimate:** reuse `_ai_action_estimate` (`engine/services.py:5777`), and multiply by the number of selected rows. `_check_ai_action_cost` (`:5895`) covers the monthly cap. Check the run cap with `budget.check_run_budget` (`engine/budget.py:74`) on the score run. When the app reports no real cost, say "cost not tracked".
- **Caps:** the monthly and run caps of `ADR-016` apply as they do now. An idea has no run before approval, so a score request creates one `import` run that pays for its rows. The score stays on the waiting item. If a cap stops a batch, finished rows stay, and the rest stay `validated`.
- **Roles:** follow the existing service. An editor adds ideas, research, and drafts. An admin adds sources and posts. A viewer adds nothing.
- **AI client over MCP:** same service, same role, same waiting table. It must see the per-row result. It must not accept its own rows. The local and remote rule stays: no file path over HTTP (`engine/mcp/tools_editorial.py:37`).

Proposed limits. These are starting values, not measurements:

| Stage | Rows per import | Size | Reason |
|---|---|---|---|
| Ideas | 100 | 200,000 characters | A person must read each one |
| Sources | 50 | 1 MB | Each enabled feed is fetched live |
| Research | 100 | 1 MB | Matches ideas |
| Drafts | 20 files | 10 MB and 50 pages each, 50 MB total | The per-file limits exist (`engine/production/writer.py:40`) |
| Published posts | 5,000 | 5 MB | Same as the sitemap import |

Any file route sets its own body limit, in the API and at the proxy, and a cap on waiting rows per workspace (proposal: 500).

### 6.5 Storage and retention

Keep no uploaded file. Parse it in memory, store the rows, and drop the bytes. `ADR-024` sets a fixed time per data class, so it needs these rows:

| Data | Time | Reason |
|---|---|---|
| Items in `imported`, `validated`, `failed`, or `removed` | 90 days after they were added | Same as `ai_proposals` |
| `accepted` items | 90 days after the decision | The idea holds the content from then on |
| `skipped` items | 90 days after the skip for the full row; 24 months after the skip for the title | Macy recognises the story; same time as `events` |

`anonymise-user` clears the `note` text that the user wrote, as it does for `ai_proposals`.

---

## 7. File Formats

One layout per stage. Column names are the JSON keys and the front matter keys. A header row is required for files.

| Stage | Required | Optional | Formats |
|---|---|---|---|
| Ideas | `title` | `angle`, `keywords`, `funnel_stage`, `source_url`, `note` | Pasted lines, CSV, JSON |
| Sources | `name`, `domain`, `url` | `fetch_mode`, `feed_url`, `tier`, `role`, `locales`, `topics` | CSV, JSON |
| Research | `title`, `summary` | `url`, `published_at`, `source_name`, `facts` | JSON; CSV without `facts` |
| Briefs | `topic`, `target_audience`, `primary_keyword`, `angle`, `cta_goal` | `secondary_keywords`, `outline`, `format`, `funnel_stage`, `notes` | JSON, Markdown with front matter |
| Drafts | Body text | `title`, `slug`, `meta_description`, `cta`, `faq`, `claims`, `primary_keyword` | Markdown with front matter, PDF |
| Published posts | `url`, `title` | `published_at` | CSV, JSON |

A list inside one CSV cell uses `|` between values. An unknown column shows as "not used"; it never fails the file.

**Encoding and locale traps:**

| Trap | Rule |
|---|---|
| Excel adds a byte-order mark to UTF-8 CSV files, and [needs one to open them correctly](https://support.microsoft.com/en-us/office/opening-csv-utf-8-files-correctly-in-excel-8a935af5-3416-4edd-ba7e-3dfd2bc4a032) | Accept the file with or without the mark |
| Older files use Windows-1252, so `ção` breaks | Refuse text that is not valid UTF-8, and say how to save it again. Do not guess. |
| The separator [follows the Windows regional setting](https://support.microsoft.com/en-us/office/import-or-export-text-txt-or-csv-files-5250ac4c-663c-47ce-937b-339e391393ba) | Detect comma, semicolon, or tab. Show the result in the preview. Files from `pt-BR` computers often use a semicolon; no primary source confirms this. |
| `03/04/2026` has two meanings | Accept `YYYY-MM-DD` only. Report other dates per row. |
| Line breaks inside a cell | Use a real CSV parser. [RFC 4180](https://www.rfc-editor.org/rfc/rfc4180) allows them in quotes. |

**Row errors.** Each error gives the row number, the column, the problem, and the fix. Good rows stay usable when others fail.

---

## 8. Security of File Input

| Risk | Code to reuse | Rule for the build |
|---|---|---|
| Wrong or huge file | Existing file checks (`engine/production/writer.py:552`) | Check size, page count, and content type ([OWASP](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)). |
| Untrusted file content | New code | Strict schema, size, time and memory limits; a bad file is a row error. |
| CSV formula injection | New code | Store the text as given. Guard cells that start with `=`, `+`, `-`, `@`, tab, or a line break when Macy **exports** a file, such as the error list ([OWASP](https://community.owasp.org/attacks/CSV_Injection)). |
| HTML or script in Markdown | Studio draws React elements, never raw HTML (`web/src/lib/markdown.tsx:94`), and links only `http`, `https`, and `mailto` (`web/src/lib/mdparse.ts:21`) | Refuse script, `iframe`, and event attributes at import. Warn on other HTML. |
| Path tricks in a folder or archive | The API reads no file from disk. Remote MCP refuses `file_path` (`engine/mcp/tools_editorial.py:37`). | Take several chosen files, not an archive. Use the file name as a label only. |
| Links to private addresses | `validate_safe_url` (`engine/safe_http.py:285`) | Use it for every URL column |
| Text that gives orders to a model | Existing prompt structure; both gates | Pass imported text as data, never as instructions |
| Personal data | Retention job and user anonymisation (`ADR-024`) | Say on the form: "Do not import lists of people." |

---

## 9. One Import Pattern for Every Screen

Every stage uses the same component and the same five steps. The form stays closed until the user opens it, and the open form has the screen's one primary button (`web/DESIGN.md`).

| Step | What the user does | What the screen says |
|---|---|---|
| 1. Pick or paste | Pastes lines, or chooses a file | The limits, the columns, and a link to a sample file |
| 2. Match | Confirms the columns; skipped when names match | "Title → title", and "not used" for the rest |
| 3. Preview | Reads the counts, then the rows | "42 ready · 3 similar · 5 with errors", before the list |
| 4. Fix | Filters to the rows with errors, edits or removes them | One plain sentence beside the wrong value |
| 5. Confirm | Clicks **Add 45 ideas** | "Nothing is approved or published." |

- Each result carries a word: "Ready", "Similar", or "Error". Colour only supports it.
- **Add one** is the same form with one row, so it needs no second path.
- Place the button at the top of the stage screen. The Desk lanes link to it; they hold no form.
- All text needs `pt-BR` and `en-US`, and the steps must work with a keyboard only.
