# Scope: Turn One Idea or Post into Other Content Types

**Status:** Proposal, not scheduled. Waits for the owner's answers in [section 12](#12-open-questions-for-the-owner) · **Date:** 2026-12-22 · **Code read at:** `5546184` · **Issue:** [#281](https://github.com/LesserWords/Macy/issues/281)

> **Reference:** [ADR-005](../adr/ADR-005-ports-and-plugins.md) (ports) · [ADR-010](../adr/ADR-010-data-model-principles.md) (data model) · [ADR-013](../adr/ADR-013-auth-and-approver.md) (approver) · [ADR-016](../adr/ADR-016-spend-control.md) (spend) · [ADR-021](../adr/ADR-021-publisher-port.md) (publisher) · [ADR-032](../adr/ADR-032-oss-context-overlay-and-public-readiness.md) (packs) · [ADR-034](../adr/ADR-034-white-label-brand-composition-and-persona-adaptation.md) (adapt) · [ADR-042](../adr/ADR-042-capability-enforcement-in-services.md) (capabilities) · [ADR-047](../adr/ADR-047-send-to-ai-proposals-and-targets.md) (Send to AI) · [ADR-048](../adr/ADR-048-passage-anchors-and-image-slots.md) (image slots) · [F13](../features/F13-article-writing.md) · [F15](../features/F15-draft-review-gate.md) · [F16](../features/F16-publishing.md) · [Delivery Plan](README.md)

This document scopes how Macy could turn one approved article into other content types, such as a LinkedIn post or a video script. It decides nothing. No code, issue, or ADR follows until the owner answers section 12.

## Quick Summary

- **Problem:** Macy writes blog articles only. A member who wants a social version writes it outside Macy, without the source checks or the approval record.
- **Recommendation:** Build option A first: one approved article becomes one LinkedIn text post. A person approves it, copies it, and posts it.
- **The issue's suggestion, tested:** "Blog post to LinkedIn post plus reel script" is half right. The LinkedIn post fits what Macy does today. The reel script does not, so it moves to a second slice ([section 9](#9-options-for-the-first-slice)).
- **Data:** Store derived pieces in one new table that points to the source article. Do not reuse `drafts`: four rules around it get in the way of a sibling piece ([section 5](#5-data-model-from-idea-to-pieces)).
- **Evidence against it:** Two vendor studies put LinkedIn documents above text posts for engagement ([section 4](#4-measurement)). Option A stands because Macy has no layout step to make a document, not because the evidence cancels out.
- **Publishing:** Export only. Results and page posting on LinkedIn need an app review. Posting for one person needs an app and that person's consent.
- **Evidence limit:** No source found here compares adapted posts with identical cross-posts in a controlled test. The case for adapting rests on platform rules for copies and on vendor opinion, and one vendor also recommends posting the same piece as is.

```mermaid
flowchart TD
    I["Idea, approved at Gate 1"] --> D["Blog article, approved at Gate 2"]
    D --> R{"Member chooses a format.\nMacy shows the cost first"}
    R -- "Slice 1" --> L["LinkedIn text post"]
    R -- "Slice 2" --> V["Video script or\ndocument text"]
    L --> C["Checks: limits, banned phrases,\nclaims only from the article"]
    V --> C
    C --> G{"A person decides on each piece"}
    G -- "Approve" --> E["Copy or export.\nThe person posts it"]
    G -- "Decline" --> X["Kept with a note"]
```

## 1. How Others Turn One Piece into Many

All pages were read on 2026-12-22 or 2026-12-23. Numbers in brackets point to [Sources](#sources). "Vendor" marks a company that sells a related product.

- **HubSpot Content Remix [1] (vendor):** Up to six inputs become up to six assets at a time. A person reviews each asset, then opens it in its own editor. The page says that the tool ends on 2027-02-01 and gives no reason.
- **Buffer [2], [3] (vendor):** An assistant turns one post into a version per network, and the person edits it. Buffer's guide recommends three things together: post as is where you can, repeat top posts, and adapt pieces into new formats. It advises two or three channels done well.
- **OpusClip [4] (vendor):** Cuts clips from a long video and scores each from 0 to 99. The score is a prediction, not a measured result.

**What fails, and how sure we are:**

| Failure | Evidence | Strength |
|---|---|---|
| **Copies get less reach.** Instagram can replace an identical copy with the original in recommendations. | Instagram [5] | Primary. It covers copies between accounts, not one brand's own article. |
| **Wrong format for the channel.** Instagram shows a reel to fewer people when it is low resolution, muted, watermarked, or mostly text. | Instagram [6] | Primary, from 2023 |
| **Output sounds alike.** Stories written with AI ideas were rated better one by one, and were more like each other as a group. | Doshi and Hauser [7] | Peer-reviewed. It studied short stories, not marketing. |
| **Too many formats at once.** | Buffer [3] | Vendor opinion |
| **Lost attribution.** No tool page read here describes how a derived piece keeps the source of a fact. | [1], [2] | Absence on a page is not proof that the feature is missing. |

In one survey, 89% of the 280 respondents who use AI check its output by hand [8]. It is self-reported, comes from a vendor, and was read through a news site.

**What this means for Macy.** Many tools already rewrite for a channel. Traceable facts and a recorded approval are what Macy can add. The first slice must keep both.

## 2. Channel Limits

The table covers the formats of the first two slices. All values come from the platform's own pages. **Not confirmed** means that no primary page was found, and a format pack must not enforce the value. Read the limits of any other format when it is scoped.

| Format | Length and size | Shape | Hashtags and links |
|---|---|---|---|
| **LinkedIn text post** [9] | 3,000 characters | None | Hashtag limit: not confirmed. Reach loss from links: not confirmed. |
| **LinkedIn document post** [10] | PDF, PPT, PPTX, DOC, or DOCX; 100 MB; 300 pages | Not stated | As text post |
| **Instagram reel** [11], [12], [13], [14] | Up to 20 minutes in the app; 3 seconds to 15 minutes by API. Over 3 minutes, Instagram does not recommend it to new audiences. Caption: 2,200 characters. | 9:16 recommended by API; 1.91:1 to 9:16 accepted in the app | Five hashtags in the app help, 30 in the API reference: use five. Clickable links in captions: not confirmed. |

The LinkedIn pack therefore ships with a character limit and no hashtag limit. Feeds cut long posts behind a "more" link, but the cut-off is not confirmed, so no pack encodes one. No primary page gives a correct structure for a video script.

## 3. Format and Hook Libraries

| Question | Finding |
|---|---|
| How are they organised? | Buffer groups 358 templates by intent and filters them by channel [15]. Taplio sells a feed of popular posts and prompts for opening lines [16]. Both are vendors. |
| Who curates them? | The vendor. The pages read do not explain how an entry is chosen or retired. |
| How is "works" measured? | Mostly it is not shown. Buffer's template page gives no results per template. OpusClip shows a prediction [4]. |
| Do hooks matter? | For headlines, yes; for social hooks, no direct evidence was found. A study tested thousands of headlines on one news site. It found that advice "does not always provide useful guidance as to the direction of the effects" [17]. |
| What is the risk of formulas? | Output that sounds the same [7]. Macy already looks for this between articles (`engine/quality/sameness.py:85`). |

**What this means for Macy.** Keep the first library small. Call an entry "a pattern to try", not "a pattern that works", until the workspace has its own results. Do not import popular posts from other people: that needs scraping, and it copies their text.

## 4. Measurement

**What each official API gives:**

- **LinkedIn page [18]:** Impressions, clicks, reactions, comments, and shares for 12 months. It needs a page administrator and an approved app.
- **LinkedIn person [19]:** Impressions, people reached, reactions, comments, and saves. It needs the member's consent and the same approved product [20].
- **Instagram [21]:** Views, reach, likes, saves, shares, and reel watch time, up to 48 hours late. It needs a professional account. Story numbers end after 24 hours. Results per carousel item do not exist.
- **YouTube [22], [23]:** Minutes watched and average view duration. Thumbnail impressions and click rate are not in the Analytics API; they are available in bulk reach reports from the Reporting API.

**Two limits matter most:**

1. **LinkedIn results need a business process.** The Community Management API gives results and page posting. It is open only to registered legal organisations, for commercial use, after a review [24]. Posting for one person does not need it ([section 8](#8-publishing-and-the-library)).
2. **LinkedIn limits storage [25].** Reporting data of an organisation's page, without data on single members, may be kept for one year. Members' social activity may be kept for 48 hours, and member data may not be exported from the app [31]. Totals for a person's own posts are not named, so ask LinkedIn before Macy stores them. Numbers that a client gives directly, not through the API, are outside these rules.

**Evidence against a text post.** Both vendor studies put documents above text posts for engagement; the size differs. Buffer reports 585% more for documents [26]. AuthoredUp reports 1.30 times the profile's median for documents, against 0.78 times for text [27]. In the second study, text posts still reach slightly more people than the median (1.07 times). Neither study shows a cause.

**Comparing channels.** The issue asks for this, and slice 1 does not answer it. The hand trial in [section 9](#9-options-for-the-first-slice) records views and reactions instead, typed in by hand.

## 5. Data Model: from Idea to Pieces

Line numbers refer to `5546184`. From here to the end, a line number without a file means `engine/services.py` for services and `db/schema.sql` for tables. In a table cell that names another file, it means that file.

**Today:** one `opportunities` row (`:329`) has `briefs` (`:107`), which have `drafts` (`:207`), which have `draft_claims` (`:188`). No column records a channel, a hook, or a link from one draft to another.

**Four rules get in the way of a second format under the same idea:**

| Rule today | Where | Effect on a sibling piece |
|---|---|---|
| When Macy writes, an idea has at most three draft revisions, counted over all its briefs | `engine/production/writer.py:386`–`399`; `db/schema.sql:220` | A LinkedIn post uses up the article's revisions. |
| Studio's brief actions and write preview accept only the latest brief of an idea | `_latest_approved_brief` (`:6432`) | After a LinkedIn brief, Studio refuses the article's brief. |
| Through MCP, a different format makes a new brief version | `_brief_needs_regeneration` (`:9225`) | Each switch of format becomes the latest brief, and costs money again. |
| Approval publishes when a publisher is connected | `_execute_decide_draft` (`:7311`–`7322`) | An approved LinkedIn post goes to the blog. |

**Options:**

| | 1. Import path, no schema change | 2. New columns on `drafts` | 3. New table `derived_pieces` (recommended) |
|---|---|---|---|
| **How** | Each piece becomes its own ad hoc idea, brief, and draft, as an import does (`_ensure_external_brief`, `:9679`) | Add `source_draft_id` and `channel`; relax the rules above | One row per piece version, with a tenant-safe link to the source draft |
| **Graph** | The link lives in an event payload only | A real link | A real link |
| **Services touched** | `import_external_draft` (`:9918`), rewrite, evaluation | Writer, brief, evaluation, both draft gates, publishing, run list, sameness | New services. Article services change in one way: they refuse derived formats. |
| **Cost now** | Low | High | Medium: a migration, tenant tests, an ADR |
| **Cost later** | High. Fake ideas enter the idea list, and each needs a title, a slug, and a meta description. | High. Every query on `drafts` must filter by channel. | Low. A new format adds a pack, not a table. |
| **Main risk** | Wrong counts, and no way to list the pieces of an article | Breaks the article flow | A second, smaller approval path to keep safe |

**Sketch of option 3.** The ADR fixes the final shape.

| Column | Purpose |
|---|---|
| `workspace_id`, `id`, `source_draft_id` | Tenant key with `UNIQUE (workspace_id, id)`, as `ADR-010` requires, and a composite foreign key to `drafts` |
| `format_slug`, `hook_slug`, `version` | What it is, which pattern it used, and which try. Unique per workspace, source draft, format, and version. |
| `status`, `payload` | `draft`, `ready`, `approved`, or `declined`; the text, and the claims it uses by their index in the source draft |
| `checks`, `findings` | The latest check report, with verdict, score, evaluator model, and evaluator prompt version. `quality_reports` (`:385`) is keyed to `draft_id`, so it cannot hold this one. |
| `brand_profile_id` | Composite foreign key to the brand version that the piece was checked against. It shows which banned phrases applied. |
| `run_id`, `prompt_version`, `pack_version` | Composite foreign key to the run that carries its cost ([section 7](#7-gates-safety-and-spend)), and what produced the text |
| `created_by`, `created_at`, `decided_by`, `decided_at`, `decision_note` | Who started it, and the human decision |
| `posted_url`, `posted_at` | Filled by the member after they post |

**Status rule.** `ready` means that all checks passed. An edit or a new brand version returns the piece to `draft`. The free checks then run at once. The piece stays `draft` until the member confirms the evaluator's cost and the evaluator passes it. A decision changes only a `ready` row with the current brand version, in one guarded update. An approved piece is locked. A change to it is a new version.

**When the article changes.** An approved article cannot be edited (`engine/db.py:4797`). A change is a newer draft of the same idea, so Macy can find it from `source_draft_id` and needs no hash. An article that is imported again without its brief becomes a new idea, so Macy does not link the two.

The channel comes from the format pack, so the table does not repeat it. The graph has one level: a piece never comes from another piece.

**Do not record social posts in `publications` in slice 1.** Two things treat that table or its event as blog articles:

- New ideas are dropped when their title is close to any published title (`engine/db.py:3760`, called at `engine/strategy/score.py:281`).
- The event is named `article.published` (`:7543`), and webhooks may listen for it.

## 6. Engine Fit

| Part | Reuse as is | Needed for a derived piece |
|---|---|---|
| **Format packs** | Folder layout, layered search, and slug check (`engine/config.py:90`, `:300`, `:309`) | `FormatPack` (`engine/config.py:53`) holds words, structure, rubric, and image limits. Add a kind (`article` or `derived`), a channel, a character limit, and hooks. |
| **Pack rules** | — | A derived piece must stop on an unknown or broken pack. Article services must refuse a pack of kind `derived`, on every surface. |
| **Prompt** | Prompt loading with a version tag, and `llm.structured_call` (`engine/llm.py:519`) | One new prompt file. `prompts/write_blog.md:22`–`27` asks for an H1, H2 sections, an FAQ, and a meta description. |
| **Rewrite** | The rule that passes on only facts that have a source (`engine/production/rewrite.py:48`) | A new output contract. `rewrite_draft` (`:78` in that file) returns a `ContentDraft`, which needs a title, a slug, and a meta description (`engine/contracts.py:505`). |
| **Fixed checks** | Banned phrases (`engine/quality/checks.py:720`), language (`:835`), and numbers in claims (`engine/quality/claims.py:171`) | A character limit. Skip keyword placement, meta length, and slug (`engine/quality/checks.py:609`, `:647`, `:670`). |
| **AI evaluator** | The separate-reviewer pattern | A short rubric. The article prompt expects at least 100 words and an FAQ (`prompts/evaluate.md:35`), and the blog rubric gives 20 points to search (`packs/formats/blog/rubric.yaml:8`). |
| **Sameness** | The comparison of opening and closing text with recent work (`engine/quality/sameness.py:68`). The opening check fits hooks well. | A window of recent pieces of the same format. The H2, FAQ, and heading comparisons do not apply. |
| **Similarity to the article** | `check_adaptation_uniqueness` (`engine/quality/checks.py:1091`) as a model | It compares title, slug, and body, so it needs a version for short text. |

**Claims in short copy.** Short text drops context, and this is where a true fact becomes a false one. Four rules:

1. A piece uses only claims that the approved article already has. The model gets no other facts.
2. Each fact in the piece names its claim. The review screen shows the claim and its source beside it.
3. Every number in the whole text must exist in the article, whether or not the model lists it as a claim.
4. The post shows no source list. The member can add the article link by hand.

A fixed check cannot see a lost condition, such as "in one trial" or "up to". The AI evaluator can flag it, and the approver decides.

**Images and video.** Macy stores image prompts, and a member adds the finished image (`ADR-048`). It makes no images and no video. So it can write the words for a carousel or a reel, but not the carousel or the reel.

## 7. Gates, Safety, and Spend

| Topic | Rule today | Proposal |
|---|---|---|
| **Gate 1** | A person approves the idea (`_execute_decide_topic`, `:4818`) | No second Gate 1. A piece starts only from an `approved` or `published` article, and an editor starts it by hand. |
| **Gate 2** | A person approves one draft, and only in status `pass` (`_execute_decide_draft`, `:7245`, `:7273`) | The same rule for each piece, with the same approver check (`_validate_topic_approver`, `:4779`) and an event that names the person. |
| **A batch of pieces** | The only bulk decision is reject (`bulk_reject_topics`, `:5001`) | One screen may list all pieces of an article. Each piece gets its own decision. No "approve all". |
| **Meaning of approval** | Approval can publish at once (`:7311`) | Approval means "this text may be posted". It sends nothing. |
| **Banned phrases** | A fixed check (`engine/quality/checks.py:720`) | Check every text field, including on-screen text. A match blocks approval. |
| **Banned claims** | The AI evaluator checks them (`prompts/evaluate.md:32`) | The same, plus the brand's list beside the text on the review screen. |

**Spend.** The member sees the estimate before any model call:

1. Build the full prompt and show it with its estimate, as `build_ai_action` (`:5858`) does without a model call.
2. Count both paid calls: writing the piece, and the AI evaluator (`engine/quality/evaluate.py:419`). Show one total for all chosen formats, and the budget left this month (`_monthly_budget_view`, `:5825`).
3. Before each paid call, check both caps with the existing safety factor of 1.5 (`:5892`): `check_monthly_budget` (`engine/budget.py:53`) and `check_run_budget` (`engine/budget.py:74`).
4. Ask for a clear confirmation when the cost is unknown.
5. After an edit or a new brand version, make no paid call until the member confirms a new estimate.
6. Write each call to `usage_ledger` with the piece as `entity_type` and `entity_id` (`:562`).

**Which run pays.** Each piece version (one table row) gets its own ad hoc run, for writing, evaluation, and any re-check. A new version gets a new run and a fresh run cap. The other choice is the article's run, which is how an idea's brief and draft are counted (`_check_idea_run_cap`, `:5914`). That run may have no cap left months later, so an old article could never get a piece.

**How the run is made.** Create it as `completed`, as `_create_completed_adhoc_run` does (`:9565`). A `running` run would take the campaign's single active slot (`runs_one_active`, `db/schema.sql:1201`). The helper uses the workspace's first campaign (`:9576`), so it needs a campaign parameter.

**Which campaign applies.** The source article's campaign gives the run cap and the approver. For the monthly cap, keep the rule in `primary_campaign`: the first active campaign, else the first (`engine/budget.py:46`).

**What must skip these runs.** Views, defaults, and the re-run guard (`:4355`–`4362`) that pick the latest run, of a workspace or of a campaign, must skip the runs of pieces. [#297](https://github.com/LesserWords/Macy/issues/297) tracks the same rule for other ad hoc runs. The average cost per run (`:8295`) must skip them too. Their spend still counts in the monthly total.

**First estimates.** An estimate uses paid calls of the same `stage` from the last 90 days (`engine/db.py:825`). A new stage has none, so its first estimate is `unknown`. A plugin that reports no real cost always gives `not_tracked`. Give pieces their own stages, and borrow the `write` and `evaluate` rates until they have rows. Do not reuse the `write` stage itself. The article preview takes its expected length from recent `write` rows (`engine/db.py:855`), so short posts would make articles look too cheap.

## 8. Publishing and the Library

| | Export only (recommended) | Official API |
|---|---|---|
| **LinkedIn, person** | Copy the text and paste it | **Share on LinkedIn**, a self-serve product. It needs an app and the member's consent, and allows 150 requests a day per member [28]. |
| **LinkedIn, page** | Same | **Community Management API**: `w_organization_social` [29], and app review for a registered organisation [24] |
| **Instagram** | Copy the caption; the member adds the media | A professional account, a publishing permission, and media at a public URL. Only JPEG for images [30]. |
| **Risk** | The member can change the text after approval | Tokens to store, review to pass, and versions that expire |

Three facts in the code also favour export:

- A workspace has one publisher, because the key of `workspace_integrations` is `(workspace_id, port)` (`:1066`). A LinkedIn publisher would replace the blog's publisher.
- `PublishRequest` carries a `ContentDraft` (`engine/contracts.py:551`), so the port cannot carry a social post today.
- The analytics port also allows one plugin per workspace, and keyword data can already use it (`engine/integrations/gsc_keywords.py:88`).

Scraping, browser automation, and unofficial APIs stay out, in every slice.

The PRD lists `linkedin` as a later publisher (`docs/prd/MVP-PRD.md:193`). It places social formats in phase 3, each as "new format pack + rubric" (`docs/prd/MVP-PRD.md:45`). A pack alone is not enough ([section 5](#5-data-model-from-idea-to-pieces)).

**Library.** Keep formats and hooks in packs in git, not in a database table. A maintainer edits them by PR, and an operator can add an overlay folder. Git holds the versions, and `compute_pack_version` (`engine/config.py:473`) gives a version tag. `ADR-032` rejected pack tables, because packs must work without a database.

Start with three to five hooks inside the format pack. Each entry has a slug, a one-line rule, and a neutral example. Add a table only when people who do not use git need to edit hooks often.

## 9. Options for the First Slice

| | A. Article to LinkedIn text post (recommended) | B. The issue's idea: A plus a reel script | C. A full kit with publishing |
|---|---|---|---|
| **Member gets** | One post, ready to paste | One post, and a script to film | Post, document, carousel, reel, and story, sent by API |
| **New contracts** | One: hook, body, hashtags | Two. A script needs timed beats, spoken words, and on-screen text. | Five or more |
| **Work outside Macy** | Paste | Paste, then film and edit | Design, film, and app reviews |
| **Can Macy check the result?** | Yes, all of it | The words only | The words only |
| **Time to the first real post** | Minutes after approval | Depends on filming | Depends on two platforms |
| **Rough size** | Five or six PRs | Eight or nine PRs | A milestone |
| **Main risk** | Both vendor studies put text posts below documents for engagement [26], [27] | A script that nobody films proves nothing | Large, and blocked by reviews |

**Test of the issue's suggestion:**

| Claim behind the suggestion | Finding | Verdict |
|---|---|---|
| A LinkedIn post is a good first target | It is plain text with one confirmed limit, 3,000 characters [9]. It needs no media and no API. Two vendor studies favour documents. | Holds, for effort and not for engagement |
| A reel script is a good first target | Instagram ranks the finished video [6]. Macy makes no video, so it cannot check what matters. | Does not hold |
| The two belong together | They share the source link, the gate, and the estimate. They share no output contract and no checks. | Does not hold for slice 1 |
| Two formats prove the model better than one | True, but a second text format proves it at lower cost. | Holds later |

**Why not a LinkedIn document first?** The evidence favours it [26], [27]. But a document needs a designed file, and Macy has no layout step. That is the only reason to start with text. If someone can lay out a document by hand, its words come first instead ([question 3](#12-open-questions-for-the-owner)).

### Recommendation

1. **Before any code:** Take three approved articles. Write one LinkedIn post from each by hand or with any AI tool. Post them, and note the time, the edits, and the views and reactions after one week. If someone can lay one out, post one as a document too. If nobody posts them, stop here.
2. **Slice 1:** Option A. If the answer to question 3 is yes, build the same slice for document text.
3. **Slice 2:** The reel script or the other LinkedIn format. Choose from what the first posts show, and from whether someone will film.
4. **Later, each with its own decision:** Results by API, publishing by API, and a hook table.

## 10. Smallest First Slice

**What the member does:** Open an approved article and choose **Create LinkedIn post**. Pick a hook pattern, read the estimate, and confirm. Read the post beside its claims, edit it, and approve or decline it. Copy the text, post it, and paste the URL back (optional).

**Files it would touch:**

| PR | Files | Rough size, without tests |
|---|---|---|
| 1. Decision, pack kind, and refusals | New ADR, an OpenSpec change, `engine/config.py`, `engine/services.py`, `engine/mcp/tools_editorial.py`, `engine/cli.py` | 100 lines, plus the ADR |
| 2. Table | `db/migrations/`, `db/schema.sql`, `engine/contracts.py`, `engine/db.py` | 250 lines |
| 3. Write a piece | `packs/formats/linkedin-post/` (limit, hooks, rubric), `prompts/`, a new module in `engine/production/` | 300 lines |
| 4. Check a piece | Short-text checks, sameness window, and evaluator step in `engine/quality/` | 300 lines |
| 5. Services and routes | `engine/services.py` (estimate, create, check, edit, decide, list; latest-run defaults and re-run guard), `ACTION_ROLES` (`:134`), `engine/capabilities/builtins.py`, `engine/api/` | 400 lines |
| 6. Studio | A panel on the article screen, strings in `pt-BR` and `en-US`, the offline journey test | 350 lines |

These sizes are estimates, not measurements. PRs 3 and 4 can merge into one if they stay small. The repo limit is about 400 lines per PR. The feature is its own capability, off by default (`ADR-042`).

**Left out of slice 1:** Every other format, publishing and results by API, scheduling, images, video, and layout. Also hook ranking, bulk approval, creating pieces through MCP, automatic creation, and pieces for another language or workspace.

**Checks for the build:**

- [ ] A piece starts only from an `approved` or `published` article. The article keeps its revisions, its latest brief, and its status.
- [ ] No model call happens before the member confirms an estimate that covers writing and evaluation. A reached monthly cap or run cap stops the call.
- [ ] Each paid call has its own ledger row.
- [ ] A number that is not in the article, a banned phrase in any field, or text over 3,000 characters blocks approval. Macy never cuts text silently.
- [ ] An edited piece, or a piece checked against an old brand version, cannot be approved until its checks pass again.
- [ ] An approved piece shows the brand version and the check report that it was approved with.
- [ ] Approval sends nothing to the connected publisher and adds no row to `publications`.
- [ ] A member of another workspace, or a `viewer`, cannot create or decide a piece. With team collaboration off, only the admin who created the campaign can decide.
- [ ] Each decision writes an event that names the person.
- [ ] With the capability off, every surface refuses. The latest run, of a workspace or of a campaign, is never the run of a piece.
- [ ] A failed research run can still be re-run after a piece is made.
- [ ] The article services, MCP, and CLI refuse a derived format, from the first PR on. A derived piece stops on an unknown pack.

## 11. Risks

| # | Risk | Response |
|---|---|---|
| 1 | Short copy drops a condition and makes a true fact false. | Show the claim beside the text. A person decides on each piece. |
| 2 | Posts sound alike after a few weeks. | Few hooks, a sameness warning per format, and no "best hook" default. |
| 3 | A second approval path drifts from Gate 2. | Reuse the same approver check and event rule. Test the denied cases. |
| 4 | Platform limits change. | Keep limits in the pack with a source and a date. Review them twice a year. |
| 5 | Nobody uses the posts, or text posts do badly. | The hand trial comes before any code, and records views and reactions. |

## 12. Open Questions for the Owner

| # | Question | Recommended answer |
|---|---|---|
| 1 | Which channel matters first for your brands? | LinkedIn. If it is Instagram, start with a feed caption, and plan who makes the image. |
| 2 | Will you run the hand trial with three articles before any code? | Yes. |
| 3 | Can someone lay out a document (PDF) by hand for each article? | If yes, start with the document text. If no, start with the text post. |
| 4 | Will someone film the reels in the next three months? | Decide this before slice 2. If no, choose the other LinkedIn format. |
| 5 | Does a piece from an approved article need a new Gate 1 decision? | No. The idea is already approved. |
| 6 | May one click approve several pieces? | No. One decision per piece. |
| 7 | Who may approve a piece? | The same people who approve drafts today. With team collaboration off, that is only the admin who created the campaign. With it on, any admin or editor (`engine/services.py:4798`–`4814`). |
| 8 | Do posts go out from a person's profile or a company page? If a page, is there a registered organisation that can apply for LinkedIn's API later? | A person's profile first. Slice 1 needs no API for either. A page has clearer storage rules and needs the review, so check the organisation before anyone plans results by API. |
| 9 | May we store social posts separately from articles? | Yes. Articles, their counts, and their publishing then stay as they are. |
| 10 | Must pieces have their own spend cap? | No new cap. The monthly cap and the campaign's run cap both apply to each piece. Show the cost beside the article. |
| 11 | Who maintains the hook patterns? | A maintainer, by PR. |

## What Could Not Be Confirmed

- **Platform rules:** Where LinkedIn and Instagram cut a post behind "more"; LinkedIn's hashtag limit; any loss of reach from links on LinkedIn; clickable links in Instagram captions.
- **LinkedIn storage:** How long Macy may keep totals for a person's own posts.
- **What works:** Adapted posts against identical cross-posts, opening lines on social posts, and an "ideal" script structure. No direct test was found.

## Sources

Read on 2026-12-22, except 23, 25, and 27, which were read on 2026-12-23. Instagram Help pages were read in their Portuguese version.

1. HubSpot, [Repurpose content with content remix](https://knowledge.hubspot.com/blog/repurpose-content-using-ai-with-content-remix) (updated 2026-12-08)
2. Buffer, [AI Assistant](https://buffer.com/ai-assistant)
3. Buffer, [Repurposing content guide](https://buffer.com/resources/repurposing-content-guide/) (2026-01-20)
4. OpusClip, [Virality score](https://help.opus.pro/docs/article/virality-score)
5. Instagram, [Recommendations and originality](https://creators.instagram.com/blog/recommendations-and-originality) (2024-04-30)
6. Instagram, [Ranking explained](https://about.instagram.com/blog/announcements/instagram-ranking-explained) (2023-05-31)
7. Doshi and Hauser, [Generative AI enhances individual creativity but reduces collective diversity](https://pmc.ncbi.nlm.nih.gov/articles/PMC11244532) (2024)
8. PPC Land, [report on an Ahrefs survey](https://ppc.land/ahrefs-finds-7-of-ai-using-marketers-publish-mostly-unedited-ai-content/) (secondary; 301 answers, 280 from people who use AI)
9. LinkedIn Help, [Post character limit](https://www.linkedin.com/help/linkedin/answer/a528176)
10. LinkedIn, [Documents API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/documents-api)
11. Meta, [IG User Media reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media)
12. Instagram Help, [Hashtags](https://help.instagram.com/351460621611097)
13. Instagram Help, [Reel size and ratio](https://help.instagram.com/1038071743007909)
14. Instagram Help, [Reel length](https://help.instagram.com/225190788256708)
15. Buffer, [Templates](https://buffer.com/templates)
16. Taplio, [home page](https://taplio.com/) (marketing copy)
17. Banerjee and Urminsky, [The Language That Drives Engagement](https://ideas.repec.org/a/inm/ormksc/v44y2025i3p566-592.html), Marketing Science 44(3), 2025 (abstract only)
18. LinkedIn, [Organization share statistics](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/share-statistics)
19. LinkedIn, [Member post statistics](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/members/post-statistics)
20. LinkedIn, [Increasing access](https://learn.microsoft.com/en-us/linkedin/marketing/increasing-access)
21. Meta, [Instagram media insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights)
22. YouTube, [Analytics metrics](https://developers.google.com/youtube/analytics/metrics)
23. YouTube, [Reporting API channel reports](https://developers.google.com/youtube/reporting/v1/reports/channel_reports)
24. LinkedIn, [Community Management app review](https://learn.microsoft.com/en-us/linkedin/marketing/community-management-app-review)
25. LinkedIn, [Data storage requirements](https://learn.microsoft.com/en-us/linkedin/marketing/data-storage-requirements)
26. Buffer, [Best content format, 45 million posts](https://buffer.com/resources/data-best-content-format-social-media/) (vendor)
27. AuthoredUp, [Best performing content on LinkedIn](https://authoredup.com/blog/best-performing-content-on-linkedin) (vendor)
28. LinkedIn, [Share on LinkedIn](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/share-on-linkedin)
29. LinkedIn, [Posts API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api)
30. Meta, [Instagram content publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing.md)
31. LinkedIn, [Restricted uses of Marketing APIs and data](https://learn.microsoft.com/en-us/linkedin/marketing/restricted-use-cases) (updated 2025-08-29)
