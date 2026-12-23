# Scope: Turn One Idea or Post into Other Content Types

**Status:** Proposal, not scheduled. Waits for the owner's answers in [section 12](#12-open-questions-for-the-owner) · **Date:** 2026-12-22 · **Code read at:** `5546184` · **Issue:** [#281](https://github.com/LesserWords/Macy/issues/281)

> **Reference:** [ADR-005](../adr/ADR-005-ports-and-plugins.md) (ports) · [ADR-010](../adr/ADR-010-data-model-principles.md) (data model) · [ADR-013](../adr/ADR-013-auth-and-approver.md) (approver) · [ADR-016](../adr/ADR-016-spend-control.md) (spend) · [ADR-021](../adr/ADR-021-publisher-port.md) (publisher) · [ADR-032](../adr/ADR-032-oss-context-overlay-and-public-readiness.md) (packs) · [ADR-034](../adr/ADR-034-white-label-brand-composition-and-persona-adaptation.md) (adapt) · [ADR-042](../adr/ADR-042-capability-enforcement-in-services.md) (capabilities) · [ADR-047](../adr/ADR-047-send-to-ai-proposals-and-targets.md) (Send to AI) · [ADR-048](../adr/ADR-048-passage-anchors-and-image-slots.md) (image slots) · [F13](../features/F13-article-writing.md) · [F15](../features/F15-draft-review-gate.md) · [F16](../features/F16-publishing.md) · [Delivery Plan](README.md)

This document scopes how Macy could turn one approved article into other content types, such as a LinkedIn post or a video script. It decides nothing. No code, issue, or ADR follows until the owner answers section 12.

## Quick Summary

- **Problem:** Macy writes blog articles only. A member who wants a social version writes it outside Macy, without the source checks or the approval record.
- **Recommendation:** Build option A first: one approved article becomes one LinkedIn text post. A person approves it, copies it, and posts it.
- **The issue's suggestion, tested:** "Blog post to LinkedIn post plus reel script" is half right. The LinkedIn post fits what Macy does today. The reel script does not, so it moves to a second slice ([section 9](#9-options-for-the-first-slice)).
- **Data:** Store derived pieces in one new table that points to the source article. Do not reuse `drafts`: four rules around it get in the way of a sibling piece ([section 5](#5-data-model-from-idea-to-pieces)).
- **Publishing:** Export only. The LinkedIn and Instagram APIs both need account or app steps that a first slice does not justify.
- **Evidence limit:** No source found here compares adapted posts with identical cross-posts in a controlled test. The case for adapting rests on platform rules and vendor advice.

```mermaid
flowchart TD
    I["Idea, approved at Gate 1"] --> D["Blog article, approved at Gate 2"]
    D --> R{"Member chooses a format.\nMacy shows the cost first"}
    R -- "Slice 1" --> L["LinkedIn text post"]
    R -- "Slice 2" --> V["Short video script"]
    R -- "Later" --> O["Document or carousel text"]
    L --> C["Checks: limits, banned phrases,\nclaims only from the article"]
    V --> C
    O --> C
    C --> G{"A person decides on each piece"}
    G -- "Approve" --> E["Copy or export.\nThe person posts it"]
    G -- "Decline" --> X["Kept with a note"]
```

---

## 1. How Others Turn One Piece into Many

All pages were read on 2026-12-22. Numbers in brackets point to [Sources](#sources). "Vendor" marks a company that sells a related product.

| Who | What is automated | Where a person stays | Limits seen |
|---|---|---|---|
| HubSpot Content Remix [1] (vendor) | Up to six inputs become up to six assets at a time, across blog, social, SMS, and more | The person reviews each asset, then opens it in its own editor | The page announces the end of the tool on 2027-02-01. It points users to an assistant and a campaign agent, and gives no reason. |
| Buffer AI Assistant [2] (vendor) | One post becomes a version per network | The person asks for it, and edits before posting | The page does not describe a link back to the source. |
| OpusClip [3] (vendor) | Cuts clips from a long video and gives each a score from 0 to 99 | The person picks the clips | The score is a prediction, not a measured result. |
| Buffer's repurposing guide [4] (vendor) | Not a tool: a workflow | The person picks channels when they plan the piece | It advises two or three channels, and adapting instead of reposting. |

**What fails, and how sure we are:**

| Failure | Evidence | Strength |
|---|---|---|
| **Copies get less reach.** Instagram can replace an identical copy with the original in recommendations, and leaves out accounts that mostly repost others' work. | Instagram [5] | Primary. It covers copies between accounts, not one brand's own article. |
| **Wrong format for the channel.** Instagram shows a reel to fewer people when it is low resolution, muted, watermarked, or mostly text. | Instagram [6] | Primary, from 2023 |
| **Output sounds alike.** Stories written with AI ideas were rated better one by one, and were more like each other as a group. | Doshi and Hauser [7] | Peer-reviewed. It studied short stories, not marketing. |
| **Too many formats, stale topics.** | Buffer [4] | Vendor opinion |
| **Lost attribution.** No tool page read here describes how a derived piece keeps the source of a fact. | [1], [2] | Absence on a page is not proof that the feature is missing. |

One survey reports that 89% of marketers who use AI check its output by hand [8]. It is self-reported, comes from a vendor, and was read through a news site.

**What this means for Macy.** Rewriting for a channel is common and cheap to copy. Traceable facts and a recorded approval are what Macy can add. The first slice must keep both.

---

## 2. Channel Limits

**P** means a page of the platform itself, read on 2026-12-22. **Not confirmed** means that no primary page was found. A format pack must not enforce a value that is not confirmed.

| Format | Length and size | Shape | Hashtags and links | Source |
|---|---|---|---|---|
| **Instagram feed post** | Caption: 2,200 characters. Image: 8 MB by API. | 1.91:1 to 3:4 in the app; to 4:5 by API | Five hashtags in the app help; 30 in the API reference. Clickable links in captions: not confirmed. | P [9], [10], [11] |
| **Instagram carousel** | Up to 20 photos or videos | One orientation for all | As feed post | P [12], [13] |
| **Instagram reel** | Up to 20 minutes in the app; 3 seconds to 15 minutes by API. Over 3 minutes, Instagram does not recommend it to new audiences. | 9:16 recommended by API; 1.91:1 to 9:16 accepted in the app | As feed post | P [10], [14], [15] |
| **Instagram story** | Video by API: 3 to 60 seconds | 9:16 recommended | The API cannot add link, poll, or location stickers. | P [10] |
| **LinkedIn text post** | 3,000 characters | None | Hashtag limit: not confirmed. Reach loss from links: not confirmed. | P [16] |
| **LinkedIn document post** | PDF, PPT, PPTX, DOC, or DOCX; 100 MB; 300 pages | Not stated | As text post | P [17] |
| **LinkedIn video** | 3 seconds to 15 minutes; 75 KB to 5 GB | 1:2.4 to 2.4:1 | As text post | P [18]; the page is about two years old |
| **Short video script** (YouTube Shorts) | Video up to 3 minutes | Square or vertical | Title: 100 characters. Description: 5,000 characters. | P [19], [20] |
| **Longer video script** | No script limit found | Not a script property | As above | P [20] |

**Structure:**

- **Video scripts:** YouTube reports the share of viewers who still watch after the first 30 seconds [21]. This supports a strong opening. No primary page gives a correct script structure.
- **Text posts:** Feeds cut long posts behind a "more" link. The exact cut-off for LinkedIn and Instagram is not confirmed. Do not encode one.
- **Conflicts:** Instagram's own pages disagree on hashtags and on the image ratio. Use the stricter value: five hashtags, and 4:5.

---

## 3. Format and Hook Libraries

| Question | Finding |
|---|---|
| How are they organised? | Buffer groups 358 templates by intent and filters them by channel [22]. Taplio sells a feed of popular posts and prompts for opening lines [23]. Both are vendors. |
| Who curates them? | The vendor. The pages read do not explain how an entry is chosen or retired. |
| How is "works" measured? | Mostly it is not shown. Buffer's template page gives no results per template. OpusClip shows a prediction [3]. |
| Do hooks matter? | Yes, but the direction is hard to predict. A study of thousands of headline tests found that the advice "does not always provide useful guidance as to the direction of the effects" [24]. It covers one news site. |
| What is the risk of formulas? | Output that sounds the same [7]. Macy already looks for this between articles (`engine/quality/sameness.py:85`). |

**What this means for Macy.** Keep the first library small. Call an entry "a pattern to try", not "a pattern that works", until the workspace has its own results. Do not import popular posts from other people: that needs scraping, and it copies their text.

---

## 4. Measurement

| Channel | What the official API gives | What it needs | What it cannot give |
|---|---|---|---|
| **Instagram** [25] | Views, reach, likes, comments, saves, shares; average watch time and skip rate for reels | A professional account and an insights permission. Standard access covers accounts that you own or manage; other accounts need app review and business verification [26]. | Results per carousel item. Story numbers after 24 hours. Results can be up to 48 hours late. |
| **LinkedIn page** [27] | Impressions, clicks, likes, comments, shares, engagement, for the last 12 months | A page administrator, `rw_organization_admin`, and an approved app [28] | Sponsored results in the same call |
| **LinkedIn person** [29] | Impressions, people reached, reactions, comments, saves, link clicks | `r_member_postAnalytics`, which belongs to the same approved product [30] | Anything without the member's own consent |
| **YouTube** [31] | Minutes watched, average view duration, average share viewed | The channel owner's consent | Thumbnail impressions and click rate are not in the metrics list. |

**Two limits matter most:**

1. **LinkedIn access is a business process.** The API is open only to registered legal organisations, for commercial use [28]. The first tier allows 500 calls a day per app, for testing within twelve months [30].
2. **LinkedIn limits storage.** Member activity data may be kept for 48 hours only, and may not leave the app [32]. The page does not say if totals per post count as member activity. Get an answer before Macy stores any LinkedIn result.

**A benchmark to read with care.** Buffer reports a median engagement rate of 21.77% for LinkedIn document posts [33]. It puts that at 585% above text posts. The study covers its own customers and shows no cause. It is still the best argument against a text post as the first format, and [section 9](#9-options-for-the-first-slice) answers it.

---

## 5. Data Model: from Idea to Pieces

Line numbers refer to `5546184`. From here to the end, a line number without a file means `engine/services.py` for services and `db/schema.sql` for tables. In a table cell that names another file, it means that file.

**Today:** one `opportunities` row (`:329`) has `briefs` (`:107`), which have `drafts` (`:207`), which have `draft_claims` (`:188`). No column records a channel, a hook, or a link from one draft to another.

**Four rules get in the way of a second format under the same idea:**

| Rule today | Where | Effect on a sibling piece |
|---|---|---|
| When Macy writes, an idea has at most three draft revisions, counted over all its briefs | `engine/production/writer.py:386`–`399`; `drafts_revision_check` (`:220`) | A LinkedIn post uses up the article's revisions. |
| Studio's brief actions and write preview accept only the latest brief of an idea | `_latest_approved_brief` (`:6432`) | After a LinkedIn brief, Studio refuses the article's brief. |
| Through MCP, a different format makes a new brief version | `_brief_needs_regeneration` (`:9225`) | Each switch of format becomes the latest brief, and costs money again. |
| Approval publishes when a publisher is connected | `_execute_decide_draft` (`:7311`–`7322`) | An approved LinkedIn post goes to the blog. |

**Options:**

| | 1. Import path, no schema change | 2. New columns on `drafts` | 3. New table `derived_pieces` (recommended) |
|---|---|---|---|
| **How** | Each piece becomes its own ad hoc idea, brief, and draft, as an import does (`_ensure_external_brief`, `:9679`) | Add `source_draft_id` and `channel`; relax the rules above | One row per piece version, with a tenant-safe link to the source draft |
| **Graph** | The link lives in an event payload only | A real link | A real link |
| **Services touched** | `import_external_draft` (`:9918`), rewrite, evaluation | Writer, brief, evaluation, both draft gates, publishing, run list, sameness | New services. Article services change in one way: they refuse derived formats ([section 6](#6-engine-fit)). |
| **Cost now** | Low | High | Medium: a migration, tenant tests, an ADR |
| **Cost later** | High. Fake ideas enter the idea list, and each needs a title, a slug, and a meta description. | High. Every query on `drafts` must filter by channel. | Low. A new format adds a pack, not a table. |
| **Main risk** | Wrong counts, and no way to list the pieces of an article | Breaks the article flow | A second, smaller approval path to keep safe |

**Sketch of option 3.** The ADR fixes the final shape.

| Column | Purpose |
|---|---|
| `workspace_id`, `id` | Tenant key, as `ADR-010` requires |
| `source_draft_id` | Composite foreign key `(workspace_id, source_draft_id)` to `drafts` |
| `format_slug`, `hook_slug`, `version` | What it is, which pattern it used, and which try. Unique per workspace, source draft, format, and version. |
| `status` | `draft`, `ready`, `approved`, `declined` |
| `payload` | Text and the claims it uses, by their index in the source draft |
| `prompt_version`, `pack_version` | What produced it |
| `created_by`, `created_at` | Who started it, and when |
| `decided_by`, `decided_at`, `decision_note` | The human decision |
| `posted_url`, `posted_at` | Filled by the member after they post |

**Status rule.** `ready` means that all checks passed. An edit returns the piece to `draft`, and the checks run again. A decision changes only a `ready` row, as Gate 2 does with `pass`. An approved piece is locked. A change to it is a new version.

**When the article changes.** An approved article cannot be edited (`engine/db.py:4797`). A change is a newer draft of the same idea, so Macy can find it from `source_draft_id` and needs no hash.

The channel comes from the format pack, so the table does not repeat it. The graph has one level: a piece never comes from another piece. This keeps every fact one step from its article.

**Do not record social posts in `publications` in slice 1.** Two things treat that table or its event as blog articles:

- New ideas are dropped when their title is close to any published title (`engine/db.py:3760`, called at `engine/strategy/score.py:281`).
- The event is named `article.published` (`:7543`), and webhooks may listen for it.

---

## 6. Engine Fit

| Part | Reuse as is | Needed for a derived piece |
|---|---|---|
| **Format packs** | Folder layout, layered search, and slug check (`engine/config.py:90`, `:300`, `:309`) | `FormatPack` (`engine/config.py:53`) holds words, structure, rubric, and image limits. Add channel, character limits, hashtag limit, and hooks. |
| **Pack failure** | — | An unknown or broken pack silently becomes an 800 to 2,500 word blog pack (`engine/strategy/brief.py:80`). A derived piece must stop with an error instead. |
| **Format lists** | Fixed lists keep new formats out of Studio's pickers, the REST API, and one CLI command: `engine/api/routes_editorial.py:34` and `:681`, `engine/cli.py:1194`, `web/src/pages/ContentIdeas.tsx:28`, `web/src/components/ImportDraft.tsx:11` | — |
| **Format guard** | — | `require_format_slug` (`engine/config.py:309`) accepts any pack folder, and MCP takes any text as a format (`engine/mcp/tools_editorial.py:54`). A LinkedIn pack could so become a normal draft, and its approval would send it to the blog. Give each pack a kind, `article` or `derived`. Article services must refuse `derived`. |
| **Prompt** | Prompt loading with a version tag, and `llm.structured_call` (`engine/llm.py:519`) | One new prompt file. `prompts/write_blog.md:22`–`27` asks for an H1, H2 sections, an FAQ, and a meta description. |
| **Rewrite** | The rule that passes on only facts that have a source (`engine/production/rewrite.py:48`) | A new output contract. `rewrite_draft` (`:78` in that file) returns a `ContentDraft`, which needs a title, a slug, and a meta description (`engine/contracts.py:505`). |
| **Fixed checks** | Banned phrases (`engine/quality/checks.py:720`), language (`:835`), and numbers in claims (`engine/quality/claims.py:171`) | Character and hashtag limits. Skip keyword placement, meta length, and slug (`engine/quality/checks.py:609`, `:647`, `:670`). |
| **AI evaluator** | The separate-reviewer pattern | A short rubric. Today's prompt fails a draft under 100 words or without an FAQ (`prompts/evaluate.md:35`), and the blog rubric gives 20 points to search (`packs/formats/blog/rubric.yaml:8`). |
| **Idea scoring** | Not needed. The article already passed it. | — |
| **Sameness** | The idea of comparing recent work | A comparison with recent pieces of the same format. The current one compares H2, FAQ, and CTA shape (`engine/quality/sameness.py:85`). |
| **Similarity to the article** | `check_adaptation_uniqueness` (`engine/quality/checks.py:1091`) as a model | It compares title, slug, and body, so it needs a version for short text. |

**Claims in short copy.** Short text drops context, and this is where a true fact becomes a false one. Four rules:

1. A piece uses only claims that the approved article already has. The model gets no other facts and does no new research.
2. Each fact in the piece names the claim it came from. The review screen shows the claim and its source beside it.
3. Every number in the piece must exist in the article. Check the whole text, because `check_fact_claims_have_source` (`engine/quality/checks.py:176`) sees only the claims that the model lists.
4. The post itself shows no source list. The member can add the article link by hand.

A fixed check cannot see a lost condition, such as "in one trial" or "up to". The AI evaluator can flag it, and the approver decides.

**Images and video.** Macy stores image prompts, and a member adds the finished image (`ADR-048`). It makes no images and no video. So it can write the words for a carousel or a reel, but not the carousel or the reel.

---

## 7. Gates, Safety, and Spend

| Topic | Rule today | Proposal |
|---|---|---|
| **Gate 1** | A person approves the idea (`_execute_decide_topic`, `:4818`) | No second Gate 1. A piece starts only from an `approved` or `published` article, and an editor starts it by hand. |
| **Gate 2** | A person approves one draft, and only in status `pass` (`_execute_decide_draft`, `:7245`, `:7273`) | The same rule for each piece, with the same approver check (`_validate_topic_approver`, `:4779`) and an event that names the person. |
| **A batch of pieces** | The only bulk decision is reject (`bulk_reject_topics`, `:5001`) | One screen may list all pieces of an article. Each piece gets its own decision. No "approve all". |
| **Meaning of approval** | Approval can publish at once (`:7311`) | Approval means "this text may be posted". It sends nothing. |
| **An edit to a piece** | An edited article returns to `draft` and needs a new check (`edit_draft`, `:5402`) | The same rule. Nobody can approve text that the checks did not see. |
| **The article changes later** | An approved article is locked; a change is a newer draft | The piece shows "a newer version of the article exists". The member checks it or makes a new version. |
| **Banned phrases** | Fixed check on the article's text fields (`engine/quality/checks.py:720`); image slots are not covered | The same, over the hook, body, hashtags, and on-screen text. A match blocks approval. |
| **Banned claims** | Prompt and AI evaluator only (`prompts/evaluate.md:32`) | The same, plus the brand's list beside the text on the review screen. |

**Spend.** The member sees the estimate before any model call:

1. Build the full prompt and show it with its estimate, as `build_ai_action` (`:5858`) does without a model call.
2. Count both paid calls: writing the piece, and the AI evaluator (`engine/quality/evaluate.py:419`). Show one total for all chosen formats, and the budget left this month (`_monthly_budget_view`, `:5825`).
3. Before each paid call, check the monthly cap with the existing safety factor of 1.5 (`:5892`, `:5895`).
4. Ask for a clear confirmation when the cost is unknown.
5. Run the free checks again after an edit. Show a new estimate before the AI evaluator runs again.
6. Write each call to `usage_ledger` with the piece as `entity_type` and `entity_id` (`:562`).

**One gap to design for.** The estimate uses paid calls of the same `stage` from the last 90 days (`engine/db.py:825`). A new stage has none, so its first estimate is `unknown`, or `not_tracked` when the plugin reports no real cost. Give pieces their own stages, and borrow the `write` and `evaluate` rates until they have rows. The borrowed rate can belong to another model, because each stage picks its model. Do not reuse the `write` stage itself. The article preview takes its expected length from all recent `write` rows (`engine/db.py:855`), so short posts would make articles look too cheap.

---

## 8. Publishing and the Library

### Publishing

| | Export only (recommended) | Official API |
|---|---|---|
| **LinkedIn, person** | Copy the text and paste it | A self-serve product allows text, article, image, and video posts, with 150 requests a day per member [34]. |
| **LinkedIn, page** | Same | `w_organization_social` and app review for a registered organisation [28], [35] |
| **Instagram** | Copy the caption; the member adds the media | A professional account, a publishing permission, and media at a public URL. Only JPEG for images. One Meta page gives both 50 and 100 posts a day as the limit [12]. |
| **Risk** | The member can change the text after approval | Tokens to store, review to pass, and versions that expire |

Three facts in the code also favour export:

- A workspace has one publisher, because the key of `workspace_integrations` is `(workspace_id, port)` (`:1066`). A LinkedIn publisher would replace the blog's publisher.
- `PublishRequest` carries a `ContentDraft` (`engine/contracts.py:551`), so the port cannot carry a social post today.
- The analytics port also allows one plugin per workspace, and keyword data can already use it (`engine/integrations/gsc_keywords.py:88`).

Scraping, browser automation, and unofficial APIs stay out, in every slice.

The PRD lists `linkedin` as a later publisher (`docs/prd/MVP-PRD.md:193`). It places social formats in phase 3, each as "new format pack + rubric" (`docs/prd/MVP-PRD.md:45`). This document agrees with the pack, and adds that a pack alone is not enough ([section 5](#5-data-model-from-idea-to-pieces)).

### Library

| Question | Packs in git (recommended) | A database table |
|---|---|---|
| **Who edits** | A maintainer by PR; an operator by an overlay folder (`ADR-032`) | An admin in Studio |
| **Versioning** | Git history. `compute_pack_version` (`engine/config.py:433`) exists, but no engine code calls it yet. | A version column and an audit event |
| **Works without a database** | Yes | No. `ADR-032` rejected pack tables for this reason. |
| **Cost** | Low | High: screens, roles, and tests |

Start with three to five hooks inside the format pack. Each entry has a slug, a one-line rule, and a neutral example. Add a table only when people who do not use git need to edit hooks often.

---

## 9. Options for the First Slice

| | A. Article to LinkedIn text post (recommended) | B. The issue's idea: A plus a reel script | C. A full kit with publishing |
|---|---|---|---|
| **Member gets** | One post, ready to paste | One post, and a script to film | Post, document, carousel, reel, and story, sent by API |
| **New contracts** | One: hook, body, hashtags | Two. A script needs timed beats, spoken words, and on-screen text. | Five or more |
| **Work outside Macy** | Paste | Paste, then film and edit | Design, film, and app reviews |
| **Can Macy check the result?** | Yes, all of it | The words only | The words only |
| **Time to the first real post** | Minutes after approval | Depends on filming | Depends on two platforms |
| **Rough size** | Four PRs | Six or seven PRs | A milestone |
| **Main risk** | Text posts may get less engagement than documents [33] | A script that nobody films proves nothing | Large, and blocked by reviews |

**Test of the issue's suggestion:**

| Claim behind the suggestion | Finding | Verdict |
|---|---|---|
| A LinkedIn post is a good first target | It is plain text with one confirmed limit, 3,000 characters [16]. It needs no media and no API. | Holds |
| A reel script is a good first target | Instagram ranks the finished video [6]. Macy makes no video, so it cannot check what matters. | Does not hold |
| The two belong together | They share the source link, the gate, and the estimate. They share no output contract and no checks. | Does not hold for slice 1 |
| Two formats prove the model better than one | True, but a second text format proves it at lower cost. | Holds later |

**Why not a LinkedIn document first?** Buffer's numbers favour it [33]. But a document needs a designed PDF, and Macy has no layout step. The words for one can follow as a second pack.

### Recommendation

1. **Before any code:** Take three approved articles. Write one LinkedIn post from each by hand or with any AI tool. Post them, and note the time and the edits. If nobody posts them, stop here.
2. **Slice 1:** Option A.
3. **Slice 2:** The reel script or the document text. Choose from what the first posts show, and from whether someone will film.
4. **Later, each with its own decision:** Results by API, publishing by API, and a hook table.

---

## 10. Smallest First Slice

**What the member does:**

1. Open an approved article and choose **Create LinkedIn post**.
2. Pick a hook pattern, or leave the choice to Macy.
3. Read the estimate and confirm.
4. Read the post beside the claims it uses. Edit it if needed.
5. Approve or decline it.
6. Copy the text, post it, and paste the post's URL back (optional).

**Files it would touch:**

| PR | Files | Rough size, without tests |
|---|---|---|
| 1. Decision and table | New ADR, an OpenSpec change, `db/migrations/`, `db/schema.sql`, `engine/contracts.py`, `engine/db.py` | 300 lines |
| 2. Create a piece | `packs/formats/linkedin-post/` (limits, hooks, rubric), `prompts/`, `engine/config.py`, a new module in `engine/production/`, short-text checks and the evaluator step in `engine/quality/`. The pack kind and the refusal in `engine/services.py` and `engine/mcp/tools_editorial.py` ship here, with the pack. | 400 lines |
| 3. Services and routes | `engine/services.py` (estimate, create, check, edit, decide, list), `ACTION_ROLES` (`:134`), `engine/capabilities/builtins.py`, `engine/api/` | 350 lines |
| 4. Studio | A panel on the article screen, strings in `pt-BR` and `en-US`, the offline journey test | 350 lines |

These sizes are estimates, not measurements. The repo limit is about 400 lines per PR.

**Left out of slice 1:**

- Every other format, and pieces made from an idea that has no approved article.
- Publishing or measuring by API, and scheduling.
- Images, video, and PDF layout.
- A hook table, hook ranking, and any "predicted performance" score.
- Bulk approval, MCP tools, and automatic creation after an article is approved.
- Pieces in a second language or for another workspace. `adapt_draft_for_workspace` (`:10801`) covers whole articles only.

**Checks for the build:**

- [ ] A piece cannot start from an article that is not `approved` or `published`.
- [ ] No model call happens before the member confirms the estimate. A reached monthly cap stops the call.
- [ ] A number that is not in the article blocks approval. So does a banned phrase in any field.
- [ ] Text over 3,000 characters blocks approval and is never cut silently.
- [ ] A member of another workspace, or a `viewer`, cannot create or decide a piece.
- [ ] Approval sends nothing to the connected publisher and adds no row to `publications`.
- [ ] The article keeps its revision count, its latest brief, and its status.
- [ ] The article services, MCP, and CLI refuse a derived format.
- [ ] An edited piece cannot be approved until its checks pass again.
- [ ] The estimate covers writing and evaluation, and each call has its own ledger row.
- [ ] An unknown format stops with an error and does not fall back to the blog pack.

---

## 11. Risks

| # | Risk | Response |
|---|---|---|
| 1 | Short copy drops a condition and makes a true fact false. | Show the claim beside the text. A person decides on each piece. |
| 2 | Posts sound alike after a few weeks. | Few hooks, a sameness warning per format, and no "best hook" default. |
| 3 | A second approval path drifts from Gate 2. | Reuse the same approver check and event rule. Test the denied cases. |
| 4 | Platform limits change. | Keep limits in the pack with a source and a date. Review them twice a year. |
| 5 | The member edits the text after the copy. | Accept it. The record shows what was approved, not what was posted. |
| 6 | Nobody uses the posts. | The hand trial comes before any code. |
| 7 | The table is too narrow for scripts. | `payload` is `jsonb` and each format has its own contract, so slice 2 needs no new table. |
| 8 | Reviewers get more to read. | A member starts each piece. Macy never creates one by itself. |

---

## 12. Open Questions for the Owner

| # | Question | Recommended answer |
|---|---|---|
| 1 | Which channel matters first for your brands? | LinkedIn. If it is Instagram, start with a feed caption, and plan who makes the image. |
| 2 | Will you run the hand trial with three articles before any code? | Yes. |
| 3 | Will someone film the reels in the next three months? | Decide this before slice 2. If no, choose the document text. |
| 4 | Does a piece from an approved article need a new Gate 1 decision? | No. The idea is already approved. |
| 5 | May one click approve several pieces? | No. One decision per piece. |
| 6 | Who may approve a piece? | The same people who approve drafts today. |
| 7 | Do posts go out from a person's profile or a company page? | A person's profile first. Export works for both, but the API steps differ. |
| 8 | Is there a registered organisation that can apply for LinkedIn API access? | Not needed for slice 1. Check before anyone plans results or publishing by API. |
| 9 | Is a new table acceptable, with its own ADR? | Yes. |
| 10 | Must this be a feature that a workspace can switch off? | Yes, as its own capability, off by default (`ADR-042`). |
| 11 | Must pieces have their own spend cap? | No. The monthly cap covers them. Show their cost beside the article. |
| 12 | Who maintains the hook patterns? | A maintainer, by PR. |

---

## What Could Not Be Confirmed

- The length at which LinkedIn and Instagram cut a post behind "more".
- LinkedIn's hashtag limit, and any loss of reach from links in a post.
- Whether links in Instagram captions are clickable, from a primary page.
- Whether adapted posts do better than identical cross-posts. No direct test was found.
- Whether LinkedIn's 48-hour storage limit covers totals per post.
- Any "ideal" structure or length for a reel or a video script.
- LinkedIn's engagement by format. Vendor studies disagree: another one puts documents at only 1.3 times its average [36].

## Sources

All read on 2026-12-22. Instagram Help pages were read in their Portuguese version. Items marked † were read only as a search result.

1. HubSpot, [Repurpose content with content remix](https://knowledge.hubspot.com/blog/repurpose-content-using-ai-with-content-remix) (updated 2026-12-08)
2. Buffer, [AI Assistant](https://buffer.com/ai-assistant)
3. OpusClip, [Virality score](https://help.opus.pro/docs/article/virality-score)
4. Buffer, [Repurposing content guide](https://buffer.com/resources/repurposing-content-guide/) (2026-01-20)
5. Instagram, [Recommendations and originality](https://creators.instagram.com/blog/recommendations-and-originality) (2024-04-30)
6. Instagram, [Ranking explained](https://about.instagram.com/blog/announcements/instagram-ranking-explained) (2023-05-31)
7. Doshi and Hauser, [Generative AI enhances individual creativity but reduces collective diversity](https://pmc.ncbi.nlm.nih.gov/articles/PMC11244532) (2024)
8. PPC Land, [report on an Ahrefs survey](https://ppc.land/ahrefs-finds-7-of-ai-using-marketers-publish-mostly-unedited-ai-content/) (secondary; 301 answers)
9. Instagram Help, [Hashtags](https://help.instagram.com/351460621611097)
10. Meta, [IG User Media reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media)
11. Instagram Help, [Photo resolution and ratio](https://help.instagram.com/1631821640426723)
12. Meta, [Instagram content publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing.md)
13. Instagram Help, [Posts with several photos or videos](https://help.instagram.com/269314186824048)
14. Instagram Help, [Reel size and ratio](https://help.instagram.com/1038071743007909)
15. Instagram Help, [Reel length](https://help.instagram.com/225190788256708)
16. LinkedIn Help, [Post character limit](https://www.linkedin.com/help/linkedin/answer/a528176)
17. LinkedIn, [Documents API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/documents-api)
18. LinkedIn Help, [Video specifications](https://www.linkedin.com/help/linkedin/answer/a548372)
19. YouTube Help, [Three-minute Shorts](https://support.google.com/youtube/answer/15424877)
20. YouTube, [Videos resource](https://developers.google.com/youtube/v3/docs/videos)
21. YouTube Help, [Key moments for audience retention](https://support.google.com/youtube/answer/9314415)
22. Buffer, [Templates](https://buffer.com/templates)
23. Taplio, [home page](https://taplio.com/) (marketing copy)
24. Banerjee and Urminsky, [The Language That Drives Engagement](https://ideas.repec.org/a/inm/ormksc/v44y2025i3p566-592.html), Marketing Science 44(3), 2025 (abstract only)
25. Meta, [Instagram media insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights)
26. Meta, [Instagram platform overview](https://developers.facebook.com/docs/instagram-platform/overview)
27. LinkedIn, [Organization share statistics](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/share-statistics)
28. LinkedIn, [Community Management app review](https://learn.microsoft.com/en-us/linkedin/marketing/community-management-app-review)
29. LinkedIn, [Member post statistics](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/members/post-statistics)
30. LinkedIn, [Increasing access](https://learn.microsoft.com/en-us/linkedin/marketing/increasing-access)
31. YouTube, [Analytics metrics](https://developers.google.com/youtube/analytics/metrics)
32. LinkedIn, [Restricted uses of Marketing APIs and data](https://learn.microsoft.com/en-us/linkedin/marketing/restricted-use-cases) (updated 2025-08-29)
33. Buffer, [Best content format, 45 million posts](https://buffer.com/resources/data-best-content-format-social-media/) (vendor)
34. LinkedIn, [Share on LinkedIn](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/share-on-linkedin)
35. LinkedIn, [Posts API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api)
36. † AuthoredUp, [Best performing content on LinkedIn](https://authoredup.com/blog/best-performing-content-on-linkedin) (vendor)
