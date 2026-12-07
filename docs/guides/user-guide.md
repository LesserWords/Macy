# User & Editorial Guide

This guide explains how workspace owners and editors configure **Macy** and run the weekly content workflow using the **Streamlit Admin UI** (`app.py`).

> **Related guides:**
> - Where to get API keys, OIDC & env variables → [Environment Variables & External Credentials Guide](environment-and-credentials.md)
> - Receiving outbound notifications in n8n → [n8n Webhooks Guide](n8n-webhooks.md)
> - Publishing approved articles to any CMS via n8n → [n8n CMS Publishing Guide](n8n-publish.md)
> - CLI commands, local setup, and developer workflows → [Developer & CLI Guide](developer-guide.md)
> - VPS deployment, backups, and retention → [Operations Runbook](../runbook.md)

---

## 1. Signing In & UI Language

### Authentication
- **Staging & Production (`APP_ENV=staging` or `production`):** Click **Sign in with Google** (`st.login("google")`). Your Google account email must already hold an `owner` membership in a workspace (seeded by an operator with `macy add-owner <workspace-slug> <email>`). Accounts without membership see an access-denied message and zero workspace data.
- **Marketing Studio (`/studio/`, `M15-05`):** Click **Continue with Google**, or type your email and password. Google sign-in works only for an email that already has a Macy account. If Studio shows *No Macy account uses this Google email*, ask an admin for an invite. The button shows only when the operator sets `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and a public origin (see [environment-and-credentials.md](environment-and-credentials.md)).
- **Local Development / Testing (`APP_ENV=development` or `test`):** Set `MACY_TEST_USER_EMAIL=<email>` in your environment before launching the UI to bypass OIDC locally. This test identity is strictly refused when `APP_ENV` / `ENV` is `production` or `prod`.

### Join a Workspace from an Invite Link (`team-collab`)
1. Open the `?invite=` link that your admin sent you.
2. Check the workspace name, role, and email on the **Join Workspace** screen.
3. **New account:** Enter your name and choose a password. Click **Accept Invitation**.
4. **Existing account:** Sign in first, or enter your **current** password. Click **Accept Invitation**.
5. **Marketing Studio (`M16-02`):** Invite links from Studio open the Studio join page. If you are signed in as the invited email, click **Join workspace**. If not, type your password (new account: choose one) and click **Join workspace**, or click **Continue with Google** with the invited Google email. Google creates your account if you do not have one yet.

> The invite never changes the password of an existing account. It also never lowers a role you already hold in that workspace (`H1-01`).

### Bilingual Interface (`pt-BR` / `en-US`)
- On first login, Macy inspects your browser's `Accept-Language` header (`pt` → `pt-BR`, `en` → `en-US`, defaulting to `pt-BR`).
- Use the **Language** selector in the left sidebar at any time to switch between **Português (Brasil)** and **English (US)**. Your choice is saved to your user profile (`users.ui_locale`) and persists across sessions.
- **Important:** The sidebar **Language** selector controls only the Admin UI language. The language of generated reports, briefs, and articles is controlled separately by **Content Locale** in **Campaigns**.

---

## 2. First-Time Workspace Setup (Admin UI Screens)

Before running your first live editorial cycle, configure your workspace across five sidebar screens.

### Step 1: Integrations (`Integrations`)
Macy connects to external services through swappable **ports**. Secrets are Fernet-encrypted at rest (`APP_ENCRYPTION_KEY`) and are never displayed again after saving (only masked hints appear).

1. Select an **Integration Port** and **Plugin**:

| Port | Available Plugins | Required / Key Settings |
|---|---|---|
| `llm` | `openrouter` (live) · `fake` (offline tests) | `api_key`, `default_model`, **LLM Models by Stage** (`research`, `score`, `brief`, `write`, `evaluate`), `data_policy` (`deny` or `allow`), `base_url` |
| `feed_source` | `rss` (live) · `fake` | `user_agent`, `timeout_seconds` |
| `news_search` | `brave` (live) · `fake` | `api_key`, `count` (`1–50`), `unit_cost_usd`, `base_url`, `timeout_seconds` |
| `extractor` | `trafilatura` (live) · `fake` | `respect_robots_txt`, `include_links`, `timeout_seconds`, `user_agent` |
| `keyword_provider` | `dataforseo` (live) · `fake` | `api_login`, `api_password`, `unit_cost_usd`, `base_url`, `timeout_seconds` |
| `publisher` | `markdown_export` · `http_webhook` · `fake` | `markdown_export`: `export_dir`, `base_url`, `default_mode` (and optional `schema_json_ld`)<br>`http_webhook`: `endpoint_url`, `signing_secret`, `timeout_seconds`, `default_mode` |
| `analytics_source` | `gsc` (live) · `fake` | Hybrid Google Search Console auth (`service_account` JSON or `oauth2` client/refresh token), `site_url` |

> **Optional Audit & Rank-Tracking Toggles (`ADR-028`):** Browser accessibility (`BrowserAuditPort` / `axe-core` via `--extra audit-browser`), Google PageSpeed Insights (`PageSpeedPort`), and paid SERP rank tracking (`RankTrackerPort` gated by workspace `rank_tracking_enabled` and `usage_ledger` spend caps) toggle cleanly per workspace without changing the core pipeline.

2. Click **Save Integration**, then click **Test Connection** to verify credentials (`healthcheck()`).
   - **Tip:** For the best cost-to-quality balance, use a fast, low-cost model (`anthropic/claude-haiku-5.5`) for bulk `research` and `score` stages, and `anthropic/claude-sonnet-5.5` (`~$0.18–$0.35/post`) or `anthropic/claude-opus-5.5` (`~$0.60–$1.50/post`) for `brief`, `write`, and `evaluate`.
   - **SSRF protection:** Any private, loopback (`127.0.0.1`, `::1`), or cloud-metadata (`169.254.169.254`) URL is refused. Production URLs must use HTTPS.

### Step 2: Campaigns (`Campaigns`)
A campaign defines what language/market to target, how many articles to aim for per week, scoring priorities, and hard spend limits.

1. Fill in **Campaign Settings**:
   - **Campaign Name:** Display name (e.g., `Organic Growth BR`).
   - **Content Locale & Target Market:** e.g., `pt-BR` / `BR` or `en-US` / `US`. Saving validates that all currently configured plugins support the chosen locale (`UnsupportedLocale` otherwise).
   - **Articles per Week (`1–20`):** Determines how many top topics the Weekly Report marks as recommended (minimum `3` recommended cards shown when available) and caps how many topics can be approved per run.
   - **Run Schedule (Cron):** 5-field cron expression evaluated in the workspace timezone (default `0 9 * * 1` — Mondays at 09:00).
   - **Monthly Spend Cap (USD)** and **Per-Run Spend Cap (USD):** Required positive amounts (`run_cap_usd <= monthly_cap_usd`). Watch the live **Estimated Monthly Cost** preview below the form before saving.
   - **Campaign Goal & Scoring Weights:** Six weights (`Novelty`, `Audience Fit`, `Brand Fit`, `Competitor Gap`, `Trend`, `Urgency`) that **must sum to 100**.
2. Click **Save Campaign**. Every change writes an audit event (`settings.changed`) with before/after values.

### Step 3: Brand Profile (`Brand Profile`)
Your Brand Profile steers editorial briefs, article tone, and deterministic prohibited-phrase checks.

1. Enter:
   - **Brand Voice** & **Positioning**
   - **Capabilities** (one per line)
   - **Prohibited Claims** (one per line — claims the writer must never make)
   - **Prohibited Phrases** (one regex per line — e.g. `\bguaranteed profit\b`; invalid regex syntax is rejected immediately naming the field)
   - **CTA Rules** (one per line — e.g. TOFU vs MOFU vs BOFU call-to-action rules)
2. Click **Save Brand Profile**.
   - Every save creates an immutable new version (`v1`, `v2`, …). Generated briefs record exact `brand_version` provenance.
   - Operators can also seed the initial Acme Demo profile with `macy seed-brand <workspace-slug>`.

### Step 4: Trusted Sources (`Sources`)
Sources drive what Macy reads during research and brief evidence gathering.

- **Roles (`role`):**
  - `news` & `company`: Discovery inputs that become candidate topics in the Weekly Report.
  - `data` & `management`: Evidence inputs searched at **brief time** for verified statistics and operational context; never proposed as standalone topics.
- **Tiers (`tier`):** `1` (primary/authoritative), `2` (trade/industry), `3` (general/secondary).
- **Fetch Modes (`fetch_mode`):**
  - `feed`: Polls an RSS/Atom **Feed URL** directly (validated on save via `safe_http`).
  - `site_search`: Queries your configured `news_search` plugin scoped to the source **Domain**.
- Use the **Select Source to Edit** dropdown (`Add New Source` or pick an existing source) to add/edit entries, or click **Enable / Disable** in the source list below.
- **Tip (Prevent Duplicate Topic Proposals):** Have an operator run `macy import-sitemap <blog-sitemap-url> --workspace <slug>` so previously published blog posts are flagged as **already covered** in future reports.

### Step 5: Outbound Webhooks (`Webhooks`) — Optional
Subscribe external automation tools (such as n8n or Slack) to engine lifecycle events:
- **Pipeline events:** `topics.awaiting_approval`, `topic.decided`, `brief.created`, `run.completed`, `run.failed`, `budget.cap_reached`, `draft.awaiting_approval`, `draft.decided`, `article.published`.
- **Monitoring & integration events (`M6-03`):** `audit.score_dropped`, `audit.critical_issue`, `monitor.tls_expiring`, `integration.auth_failed`.
- On creation, **copy the `whsec_...` signing secret immediately** — it is shown only once.
- Use the **Delivery Log** tab to inspect HTTP status codes, retry counts, errors, and click **Re-send** on failed or `dead` deliveries. See [n8n Webhooks Guide](n8n-webhooks.md).

---

## 3. Running the Weekly Editorial Cycle

### A. Triggering a Run (`Runs` & `Dashboard`)
Open **Runs** to inspect the active campaign's schedule, spend caps, run history, and **Cost & Spend Overview**.
- **In the UI:** Clicking **Run now** creates a `queued` run row (refused if a run is already queued/running, or if monthly spend has reached `monthly_cap_usd`).
- **Execution & Adapter Resolution:**
  - The `worker` container (`python -m engine`) polls queued runs every `15 s` (`run_worker_tick()`), compiles weekly reports on completion, and delivers pending webhooks continuously. Operators can also trigger runs synchronously via CLI (`macy run-week <workspace> [--offline]` or `macy run-now <workspace> [--offline]`).
  - **Live vs Fake Plugins:** Any port configured under **Integrations** (`openrouter`, `brave`, `dataforseo`, `rss`, `trafilatura`, `markdown_export`, `http_webhook`) runs live even in `APP_ENV=development`. In `development`, unconfigured ports fall back to `Fake*` adapters; in `staging`/`production` (or `--offline=false`), `feed_source`/`extractor` default to `rss`/`trafilatura` and missing `llm` or `news_search` transitions the run cleanly to `blocked` (`integration_missing`).
  - **Scheduled Weekly Cron:** `schedule_cron` is exported by `macy crontab` for host cron / Supercronic; clicking **Run now** uses the background `worker` immediately without external cron setup.
- **Cost & Spend Overview** (also shown on **Dashboard**) displays:
  - Current month spend vs monthly cap and remaining budget
  - Average cost per run and average cost per published article
  - Per-run cost table and per-published-article breakdown against the **`< $5.00` pilot target**

### B. Reviewing Topics & Generating Briefs (`Weekly Report` — Gate 1)

> [!TIP]
> For a visual step-by-step walkthrough with diagrams for Web UI, CLI, and MCP, read [Interactive Visual Guide: Theme Pool & Research Depth](theme-pool-and-research-depth.md).

```mermaid
flowchart LR
    Pool["1. Review 5-30 Themes"] --> Filter["2. Filter or Hide Covered"]
    Filter --> Decision["3. Approve or Reject"]
    Decision --> Depth["4. Set Brief Depth (shallow / standard / deep)"]
    Depth --> Brief["5. Generate Brief & Draft"]
```

Once a run completes research and scoring, click **View Weekly Report** (or select **Weekly Report** in the sidebar) and pick the run:

1. **Inspect the Candidate Theme Pool (`5–30` themes):**
   - Check the top **Found / Target Themes** and **Research Depth** counters, plus any **Auto-widened** (`7d -> 14d -> 30d`) or **Partial shortlist** notice.
   - Use **Filter Themes** (`All`, `Recommended`, `Already Covered`, `Approved`, `Rejected`), **Hide already covered**, or **Bulk Reject Remaining** to triage wide pools cleanly.
   - Top *N* opportunities (matching `articles_per_week`, minimum `3`) are marked with a star as **Recommended Topic**.
   - Each card shows **Angle**, **Funnel Stage** (`TOFU`/`MOFU`/`BOFU`), **Total Score** (`/100`), **Confidence**, **Publication Date** (`Verified` or `Unverified` — unverified dates are never shown as verified), **View Original** link, **Summary**, and **Evaluation Scores & Evidence** (with `(Estimated)` badges where keyword data is not yet fetched).
2. **Make Gate 1 Decision & Choose Brief Depth (Campaign Creator `owner` only):**
   - Optionally enter a **Decision Note** and adjust the per-theme **Brief Research Depth** (`shallow`, `standard`, `deep` — enabling fast `shallow` discovery across 20–30 themes plus a targeted `deep` brief on the 1–3 winners without changing your campaign default).
   - Click **Approve** (up to `articles_per_week` approvals per run) or **Reject** (prevents the same story/duplicate cluster from being recommended in future runs).
   - Any undecided `scored` topics expire automatically when the next run begins.
3. **Inspect the Editorial Brief:**
   - Approving a topic automatically generates an **Editorial Brief** (`v1`) when a Brand Profile exists (or click **Generate Brief** if you configured the brand afterward).
   - The brief panel shows `Brand Version`, `Format`, `Topic`, `Target Audience`, `Angle`, **Target Keywords** (with search volume or `(Estimated)` label), numbered **Outline**, **CTA Goal**, and **Verified Facts** linked to evidence document IDs.
4. **Write & Evaluate the Draft:**
   - Click **Write & Evaluate Draft** below the brief. Macy drafts the article, runs all free deterministic checks (source provenance, freshness, URL status, primary keyword placement, meta/slug format, prohibited brand phrases, CTA intensity, language match via `lingua-py`, FormatPack `word_count` bounds across `blog-short`/`blog`/`blog-long`, plus optional extended SEO checks: keyword/subheading density and tiered bilingual Flesch readability using `en-US` and Martins et al. `pt-BR`), and invokes the isolated LLM evaluator (routing up to 2 automatic revisions to `brief` or `write` if needed).
   - Ready-made `.md` or `.pdf` drafts can also be imported for audit via CLI `macy import-draft` or MCP `macy_import_draft` (`deterministic_only=True` or full rubric), while structured JSON-LD (`Article`, `FAQPage`, `Product`, `LocalBusiness`, `HowTo`) and modular LLM rewrite modes (`improve`, `simplify`, `seo_optimize`) operate independently.
   - When finished, click **Open Draft Review** (or open **Draft Review** in the sidebar). If the evaluator returns `reject` (`research`), the topic is returned to the pool.

### C. Reviewing Drafts & Publishing (`Draft Review` — Gate 2)
The **Draft Review** screen shows status counters (`Awaiting Approval`, `Approved`, `Published`, `Declined`) and a draft selector. For each draft you can inspect:

1. **Decision & Publication Controls:**
   - If the draft reached 2 revisions and still had issues, a banner notes: *"Surfaced after 2 revisions for owner decision."*
   - Enter an optional **Decision Note** and click **Approve** or **Decline** (campaign creator `owner` only).
   - Once approved, click **Publish Now** (if a `publisher` plugin is configured). If a publication fails, inspect the error and click **Retry Publish**; if already published, **Re-publish** safely runs idempotently on the same `draft_id`.
   - **Staging safety rule:** When `APP_ENV=staging`, Macy always forces `mode="draft"` so staging tests never publish live content.
2. **Article Preview:** Rendered title, slug, meta description, Markdown body, FAQ pairs, and CTA.
3. **Claims & Sources Table:** Every claim (`Fact` or `Analysis`) mapped to its source document title, clickable URL, publication date, and `Verified` / `Unverified` date status.
4. **Quality Evaluation:** Evaluator verdict (`PASS` / `REVISION` / `REJECT`), overall score (`/100`), evaluator model, each **Deterministic Check** (`PASS`/`FAIL`, severity, detail), and **Evaluator Findings** (`severity`, `criterion`, `responsible_module`).
5. **Revision History & Run Cost Breakdown:** Every draft revision (`r0`, `r1`, `r2`), linked brief version, verdict/score, and stage-by-stage token + USD cost breakdown.
6. **Adapt for Another Workspace (`ADR-034`):** Export the draft by value (Markdown + source URL provenance) and stage a persona-adapted version (`macy adapt-draft` CLI or `macy_adapt_draft` MCP) into any sibling workspace with anti-cannibalization uniqueness checking (`max_similarity <= 0.65`) and zero cross-workspace DB coupling (`~$0.13/post` in Balanced Cloud).

#### Draft Studio (Marketing Studio, `M15-03`)
Open **Draft Studio** in the Studio sidebar (`/studio/`). Select a draft from the list.
1. **Edit:** Change the **Title**, **Search description**, or **Article body** in place. Click **Save changes**. The draft goes back to *Needs a quality check*. Click **Check again** before you approve it.
2. **Fact Check:** Each claim shows *Verified source* with a link, or *No source*.
3. **Quality Checklist:** Each check shows pass or fix. Click **Ask AI to Fix** on an item to get a new AI version (maximum 2). The AI writes from the brief, so it does not keep your manual edits.
4. **Publish:** Click **Approve**, then **Publish**. Confirm in the dialog. You need an `admin` or `editor` role; a `viewer` can only read.
5. **Errors:** Studio shows problems in plain words, for example *"You reached your spending limit."* with the next step.

```mermaid
flowchart LR
    Edit["Save changes"] --> Check["Check again"]
    Check -->|pass| Approve["Approve"]
    Check -->|needs changes| Fix["Ask AI to Fix"]
    Fix --> Check
    Approve --> Publish["Publish"]
```

#### Workspace switcher (Marketing Studio, `M16-01`)
- If you belong to more than one workspace, pick the workspace in the list under the workspace name in the sidebar. Studio reloads Home, Drafts, and Content Ideas for that workspace.
- Studio shows the controls for your role in each workspace. **Workspace Settings** shows only for admins.

#### Workspace Settings (Marketing Studio, `M16-01`, admins only)
- **Capabilities:** Tick or clear a capability to turn it on or off. The sidebar changes at once. **Content Compliance & JSON-LD** always stays on.
- **Team** (shows when **Team Collaboration & RBAC** is on): Type an email, pick a role, and click **Send invite**. Copy the link and send it to the person, because it does not show again. Change a member's role in the list, or click **Remove**. Click **Revoke** to cancel a pending invite.
- **Campaign** (shows when **Editorial Pipeline** is on): Tick the publishing days and set the time. Studio shows the result, for example "Every Monday at 09:00". Set articles per week and the spend caps. Pick a **Strategy** (**Growth / SEO**, **Thought Leadership**, or **Product-Led**), or keep the current one. Click **Save campaign**.
- **Trusted Sources** (shows when **Editorial Pipeline** is on): Clear the box next to a source to stop using it. To add a source, type its name and address, pick how Macy reads it, its trust level, and its role, then click **Save source**. Click **Edit** to change a source.
- **Brand Voice:** Edit the voice and positioning. Type a banned word and press **Enter** to add it; click **×** to remove it. Click **Save brand**. Under **Advanced**, click **Export YAML** to get the profile as text, or paste YAML and click **Import YAML**.
- **Connected Apps:** Pick a **Quick setup** (*Pocket Free*, *Local Ollama + Free Stack*, or *Pro Cloud*) and click **Apply preset**. Each app shows *Connected*, *Could not connect*, or *Not tested*. Click **Test** to check an app; if it fails, Studio shows the reason. To change an app, pick the **Service type** and the **App**, fill in the fields, and click **Save app**. A saved key shows as *Saved*. Leave the key field empty to keep it, or type a new key to replace it. Studio never shows a saved key.
- **Webhooks:** Type the address that receives events, tick the events to send, and click **Add webhook**. Copy the signing secret at once, because it does not show again, then click **I saved it**. Click **Delete** to remove a webhook. The delivery log shows each event with *Waiting*, *Delivered*, *Retrying*, or *Gave up*; click **Resend** to send it again now.

#### Runs (Marketing Studio, `M16-02`)
- Open **Runs** in the Studio sidebar (shows when **Editorial Pipeline** is on). The table shows each run: start time, trigger, status, stage, and cost.
- Click **Run now** to queue a run for the active campaign. You need an `admin` or `editor` role. If a run is already queued or running, Studio tells you to wait for it.
- When you approve an idea in **Content Ideas**, Studio also writes its brief if the workspace has a brand profile. If the brief fails, the idea stays approved.

#### Site & SEO Health and Connect AI (Marketing Studio, `M15-04`, `M16-02`)
- **Site & SEO Health:** Open **Site & SEO Health** in the Studio sidebar. Paste one page address and click **Check page**. Studio shows the grade (`A+` to `F`), a score for each category, and the **Top 3 fixes**. Errors come before warnings. Macy does not check private or local addresses; Studio shows a plain message for them.
- **Whole site:** Select **Whole site (up to 20 pages)**, paste the home page address, and click **Check site**. Studio follows the internal links, checks up to 20 pages, and shows the grade, the number of broken internal links, repeated page titles, and pages with no links to them.
- **Connect AI:** Click **Connect AI** in the sidebar. A drawer opens.
  - With `remote-mcp` on, the drawer shows the connector address for Claude and ChatGPT. Click **Create personal token** for Cursor, Antigravity, or another tool. Copy the token at once, because it does not show again. Your active tokens show below the button. Click **Revoke** to end a token at once.
  - With `remote-mcp` off, the drawer shows the local command `macy mcp --transport stdio`.
  - Starter prompts show in both modes.

```mermaid
flowchart LR
    Nav["Studio sidebar"] --> Seo["Site & SEO Health"]
    Seo --> Grade["Grade + Top 3 fixes"]
    Nav --> Drawer["Connect AI drawer"]
    Drawer -->|remote-mcp on| Url["Connector URL + personal token"]
    Drawer -->|remote-mcp off| Stdio["macy mcp --transport stdio"]
```

### D. Running Single-URL & Site SEO/GEO Audits (`SEO & GEO Audit`)
Open **SEO & GEO Audit** in the sidebar to audit any public blog post, landing page, or website across WordPress, Webflow, headless CMSs, or custom stacks:
1. Enter a public `URL` (`https://...`), choose your **Plan Tier** (`free` or `paid`), and set **Max Pages** (default `20` on free, up to `50` on paid plans, hard ceiling `200`).
2. Click **Run URL Audit** for a single-page score (`0–100`, grade `A+..F`) across 7 categories (`onpage`, `performance`, `usability`, `security`, `links`, `social`, `ai`/GEO), or **Run Site Crawl** for a bounded crawl detecting broken links, redirect chains, duplicate titles/meta descriptions, and orphan sitemap pages.

---

## 4. Common Errors & How to Resolve Them

| Message / Symptom | Cause | Resolution |
|---|---|---|
| `Access denied: '<email>' is not a member of any workspace` | Signed-in Google email is not registered as an owner in any workspace | Ask an operator to run `macy add-owner <workspace-slug> <email>` |
| Run status becomes `blocked` (`integration_missing`) | Live/production run lacked configured `llm` (`openrouter`) or `news_search` (`brave`) plugin | Configure the missing port in **Integrations** (verify **Test Connection**), then resume via `macy run-stage <run-id>` |
| `Integration missing for port '<port>'` | A stage requires a port (`llm`, `news_search`, `keyword_provider`, `publisher`, etc.) that has no saved row | Open **Integrations**, configure the named port, save, and click **Test Connection** |
| `Plugin '<plugin>' does not support locale '<locale>'` | Selected plugin cannot serve the campaign's `Content Locale` / `Target Market` | Switch the campaign locale/market (e.g. `pt-BR`/`BR` or `en-US`/`US`) or choose a compatible plugin |
| `Monthly budget cap reached. New runs are refused.` | Cumulative monthly spend in `usage_ledger` reached `monthly_cap_usd` | Raise `Monthly Spend Cap (USD)` in **Campaigns** or wait for the next month |
| Run status becomes `blocked` (`cap_reached`) | Run spend reached `run_cap_usd` before a paid stage call | Raise `Per-Run Spend Cap (USD)` and resume the run |
| `An active run is already queued or running for this campaign` | Database index `runs_one_active` prevents concurrent runs on one campaign | Wait for the active run to finish (`completed`/`failed`) before queuing another |
| `Forbidden` on topic/draft approval | Only the **campaign creator** (`campaigns.created_by`, role `owner`) can approve Gate 1 & Gate 2 in MVP | Sign in as the user who created the campaign |
| `Destination reported content live while PublishRequest.mode is 'draft'` | Remote CMS/n8n endpoint marked the post live (`raw.is_live=true`) when `draft` mode was requested | Fix the n8n / CMS node mapping per [n8n CMS Publishing Guide](n8n-publish.md) and click **Retry Publish** |

---

## 5. Pocket Guided Setup, Capabilities & Zero-Key Stacks (`M7`)

- **First-Boot Setup Wizard:** Starting Macy against a fresh database opens a 3-step bilingual wizard (`pt-BR` / `en-US`) to create your local admin login, toggle active capabilities (`core-compliance`, `seo-audit`, `editorial-pipeline`, `route-monitors`), pick a stack preset, and auto-seed your brand profile and sitemap from an existing website URL. Macy Studio shows this wizard in place of the sign-in page until the first workspace exists. If Macy cannot read your website, setup still finishes and Studio opens Settings so you can fill in your brand.
- **Stack Presets (`Integrations -> Stack Presets`):** Switch between `pocket_free` (zero API keys: `gnews_rss`, `autocomplete`, `rss`, `trafilatura`, `markdown_export`), `local_ollama` (`ollama` + free search/keywords), or `pro_cloud` (`openrouter`, `brave`, `dataforseo`, `http_webhook`) in one click.
- **Capability Switchboard (`macy capabilities`):** Hide unused sidebar pages and MCP tools (`editorial-pipeline`, `route-monitors`) when you only want Compliance Auditing and Brand Checking.

---

## 6. Expected Cost per Post & Budget Cap Planning

Real OpenRouter runs with the balanced stack (`anthropic/claude-haiku-5.5` for `research`/`score`, `anthropic/claude-sonnet-5.5` for `brief`/`write`/`evaluate`, zero-key RSS + `trafilatura` discovery) average **`~$0.18–$0.21` per post** cleanly passing on revision 0, and **`~$0.35` per post** with 10 scored candidates plus one automatic revision round. For the full **6-mode and stack comparison matrix**, see [Operating Modes & Expected Cost per Post](../PRODUCT-OVERVIEW.md#operating-modes--expected-cost-per-post).

### Recommended Budget Caps by Weekly Volume

| Weekly Cadence | Balanced Stack (`Haiku 5.5` + `Sonnet 5.5`) | Pro Stack (`Opus 5.5` + Brave/DataForSEO) | Suggested `Per-Run Cap` | Suggested `Monthly Cap` |
|---|---|---|---|---|
| **1 article / week** (~4/mo) | `~$0.80–$1.40 / month` | `~$2.40–$6.00 / month` (+ paid search/keywords) | `$3.00–$5.00` | `$15.00–$25.00` |
| **2–3 articles / week** (~8–12/mo) | `~$1.60–$4.20 / month` | `~$4.80–$18.00 / month` (+ paid search/keywords) | `$5.00–$10.00` | `$25.00–$40.00` |
| **5 articles / week** (~20/mo) | `~$4.00–$7.00 / month` | `~$12.00–$30.00 / month` (+ paid search/keywords) | `$10.00–$15.00` | `$50.00–$75.00` |

### Main Cost Levers
- **Stage model split:** Keep `anthropic/claude-haiku-5.5` on high-volume `research` and `score`, reserving `anthropic/claude-sonnet-5.5` (or `opus-5.5`) for `brief`, `write`, and `evaluate`.
- **Agent-Driven drafting (Mode 2B / `macy import-draft`):** When an IDE coding agent writes the article externally, Macy API cost drops to **`~$0.04–$0.10` per post** (scoring/briefing/evaluation only), or **`$0.00`** with `deterministic_only=True` / `--stateless`.
- **Pre-LLM deterministic gates & keyword caching:** All structural/SEO/brand checks run for `$0.00` before `evaluate`, DataForSEO lookups cache for 30 days, and imported blog sitemaps skip duplicate topics automatically.
- **Conservative UI estimator:** The **Campaigns** screen estimates `articles_per_week * $6.00 + $10.00` monthly headroom so hard caps still comfortably absorb 2-revision cycles and multi-source research spikes.

---

## 7. Connect Your AI (`remote-mcp`, `ADR-038`)

Open **Connect Your AI** in the sidebar to link Claude, ChatGPT, Antigravity, or Cursor to your workspace.

```mermaid
flowchart LR
    Mode{"remote-mcp Enabled?"}
    Mode -- "No (Solo Pocket)" --> Stdio["Copy macy mcp --transport stdio"]
    Mode -- "Yes (Team / Profile mcp)" --> WebOrIDE{"Client Type"}
    WebOrIDE -- "Claude / ChatGPT" --> URL["Copy /mcp URL + Browser Login"]
    WebOrIDE -- "Antigravity / Cursor" --> PAT["Create macy_pat_... Token"]
```

1. Open **Connect Your AI** in the left navigation.
2. Select **Claude / ChatGPT URL** and copy the `/mcp` URL when `remote-mcp` is enabled.
3. Select **Antigravity / Cursor Token** to create or revoke a personal `macy_pat_...` token.
4. Copy a prompt from **Starter Prompts** to run your first audit or topic review.
