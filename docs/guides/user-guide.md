# User & Editorial Guide

Use this guide to set up a workspace in **Macy Studio** and run the weekly content workflow: ideas, briefs, drafts, and publishing.

> **Reference:** [ADR-036](../adr/ADR-036-marketing-studio-react-fastapi.md) · [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md) · [ADR-040](../adr/ADR-040-unified-identity-and-oauth-authorization-server.md) · [ADR-044](../adr/ADR-044-open-design-system-design-md.md) · [F19](../features/F19-admin-ui-i18n.md) · [F22](../features/F22-pocket-and-modular-capabilities.md) · [Plan M16](../plans/M16.md) · [Developer Guide](developer-guide.md)

> **Related guides:**
> - API keys, Google sign-in, and env variables → [Environment Variables & External Credentials Guide](environment-and-credentials.md)
> - Outbound notifications in n8n → [n8n Webhooks Guide](n8n-webhooks.md)
> - Publishing approved articles to any CMS via n8n → [n8n CMS Publishing Guide](n8n-publish.md)
> - CLI commands and local setup → [Developer & CLI Guide](developer-guide.md)
> - VPS deployment, backups, and retention → [Operations Runbook](../runbook.md)

---

## Quick Summary

- **Studio:** Macy's web app. Open it at your Macy address (Pocket: `http://localhost:8000`). Every screen uses the same rules as the CLI and MCP.
- **Two approval gates:** You approve **ideas** before Macy writes a brief (Gate 1), and you approve **drafts** before Macy publishes (Gate 2).
- **Roles:** `admin` changes settings and invites people. `editor` approves and publishes. `viewer` reads only.
- **Recommended path:** Finish the Onboarding Wizard with **Pocket Free**, set a campaign and your brand voice, then click **Run now**.

---

## 1. How It Works

Macy finds ideas from your trusted sources, scores them, and waits for your decision. After you approve an idea, Macy writes a brief and a draft, checks the draft, and waits for your approval again.

```mermaid
flowchart LR
    Sources["Trusted Sources"] --> Run["Run (research + score)"]
    Run --> Ideas{"Gate 1: Content Ideas"}
    Ideas -- "Approve" --> Brief["Brief + draft"]
    Ideas -- "Skip" --> Done["Not proposed again"]
    Brief --> Check["Quality check"]
    Check --> Drafts{"Gate 2: Draft Studio"}
    Drafts -- "Approve" --> Publish["Publish"]
    Drafts -- "Needs changes" --> Fix["Edit or Ask AI to Fix"]
    Fix --> Check
```

The top bar shows only the screens that your role and the workspace capabilities allow. If you belong to two or more workspaces, a workspace strip appears above the screen tabs: click any workspace tab to switch, and Studio remembers your last workspace on reload. A number next to **Content Ideas** or **Draft Studio** tells you how many items wait for you. Studio is made for reading: forms open only when you ask for them.

| Screen | What you do there | Needs |
|---|---|---|
| **Home** (Desk) | See every idea and draft as a card in lanes (Ideas, Writing, Your review, Ready, Published), approve or skip ideas in one click, and see the monthly budget | — |
| **Content Ideas** | Approve or skip scored ideas (Gate 1) | `editorial-pipeline` |
| **Draft Studio** | Read, check, approve, and publish drafts (Gate 2) | `editorial-pipeline` |
| **Runs** | See run history and start a run | `editorial-pipeline` |
| **Site & SEO Health** | Check one page or a whole site | `seo-audit` |
| **Connect AI** | Connect Claude, ChatGPT, Cursor, or another AI tool | — |
| **Workspace Settings** | Capabilities, team, campaign, sources, brand, apps, webhooks | `admin` role |

---

## 2. Which Option Should You Pick?

Pick the quick setup that matches your budget. You can change it later in **Workspace Settings → Connected Apps**.

```mermaid
flowchart LR
    Start["Your budget"] --> Q1{"Paid AI?"}
    Q1 -- "No" --> Free["Pocket Free"]
    Q1 -- "Local model" --> Local["Local Ollama + Free Stack"]
    Q1 -- "Yes" --> Pro["Pro Cloud"]
```

| Quick setup | AI model | Search & keywords | Best for |
|---|---|---|---|
| **Pocket Free** *(default)* | None until you add one | `gnews_rss`, `autocomplete` (no keys) | Trying Macy, audits, and compliance checks |
| **Local Ollama + Free Stack** | `ollama` on your machine | `gnews_rss`, `autocomplete` | Private, no-cost drafting |
| **Pro Cloud** | `openrouter` | `brave`, `dataforseo` | Weekly publishing at full quality |

> [!TIP]
> Start with **Pocket Free**. Add an AI key in **Connected Apps** when you are ready to write drafts.

---

## 3. Step-by-Step Walkthroughs

<details>
<summary><strong>Workflow A — Sign in, join, and change the language</strong></summary>

**Sign in**
1. Open your Macy address.
2. Type your email and password, then click **Sign in**.
3. Or click **Continue with Google**. Studio shows this button only when the operator sets Google sign-in. It works only for an email that already has a Macy account or an invite.

**First start (empty database)**
1. Studio shows **Set up Macy** instead of sign-in.
2. Step 1: type your email, a password with 12 to 256 characters, and the workspace name. Click **Next**.
3. Step 2: tick the features you want, and pick a **Quick setup**. **Content Compliance & JSON-LD** always stays on. Click **Next**.
4. Step 3: type your website (optional). Click **Finish setup**.
5. If Macy cannot read your website, setup still finishes. Studio opens **Workspace Settings** so you can fill in your brand.

**Join from an invite link**
1. Open the link that your admin sent you.
2. Check the workspace name, your email, and the role.
3. New account: choose a password with 12 to 256 characters. Existing account: type your current password, or sign in first.
4. Click **Join workspace**. Or click **Continue with Google** with the invited Google email.

> The invite never changes the password of an existing account. It never lowers a role that you already hold (`H1-01`).

**Change the language**
1. Click the language button at the right end of the top bar (**Português (BR)** or **English (US)**).
2. Studio changes the labels at once and saves your choice to your profile.
3. The language of reports, briefs, and articles stays the campaign language. Change it in the campaign, not here.

</details>

<details>
<summary><strong>Workflow B — Set up the workspace (admins)</strong></summary>

Open **Workspace Settings**. Each section is a tile with a one-line summary, for example "2 articles a week". Click a tile to open its form. One form opens at a time. A tile shows only when its capability is on.

1. **Features and team → Capabilities:** Tick or clear a capability. The top bar changes at once.
2. **Features and team → Team** (`team-collab`): Type an email, pick a role, and click **Send invite**. Copy the link at once, because it does not show again. Change a member's role in the list, or click **Remove**. The list holds only open invites; click **Revoke** to cancel one.
3. **Campaign** (`editorial-pipeline`):
   - Tick the **Publishing days** and set the **Time**. Studio shows the result, for example "Every Monday at 09:00".
   - Set **Articles per week**, **Monthly spend cap (USD)**, and **Spend cap per run (USD)**. The run cap must not be more than the monthly cap.
   - Pick a **Strategy** (**Growth / SEO**, **Thought Leadership**, or **Product-Led**), or keep the current one.
   - Click **Save campaign**.
4. **Trusted Sources** (`editorial-pipeline`):
   - Clear the box next to a source to stop using it.
   - A source marked **Shared** comes with your industry pack. You can switch it on or off for this workspace. You cannot edit it. To use other settings, switch it off and add your own source.
   - To add a source, type its name and address, pick **How Macy reads it** (**News feed (RSS)** or **Site search**), the **Trust level** (`1`–`3`), and the **Source role**. Click **Save source**.
   - **News** and **Company** sources suggest topics. **Data** and **Management** sources give facts for briefs.
5. **Brand Voice:** Edit **Voice** and **Positioning**. Type a banned word and press **Enter**. Click **Save brand**. Every save makes a new brand version. Under **Advanced**, click **Export YAML** or **Import YAML**.
6. **Connected Apps:** Pick a **Quick setup** and click **Apply preset**. To change one app, pick the **Service type** and the **App**, fill in the fields, and click **Save app**. Click **Test** to check it. Studio never shows a saved key; leave the key empty to keep it.
7. **Share keys between workspaces:** In **Use apps from**, pick a workspace that you administer. Click **Use these apps**. Apps show **Inherited from** that workspace. Tick **Replace this workspace's own keys** to delete keys saved here; Studio names them and asks you to confirm. Click **Stop** on an app to stop inheriting it. Publishing and analytics are never shared. An app saved here gets the other workspace's key only if its settings are the same; with OpenRouter, the AI model may differ.
8. **Webhooks:** Type the address that receives events, tick the events, and click **Add webhook**. Copy the signing secret at once, then click **I saved it**. See [n8n Webhooks Guide](n8n-webhooks.md).
9. **Workspace colour:**
   - Open **Workspace colour**.
   - Pick a palette colour, type a custom `#rrggbb` value, or pick **Default**.
   - Click **Save colour**. The top bar and open workspace tab update at once. Members with one workspace see no bar.

| Service type | Apps | Key settings |
|---|---|---|
| AI writing model (`llm`) | `openrouter`, `ollama`, `openai_compat` | API key, model per stage, data policy |
| Local AI (`llm_local`, optional, admins only) | `ollama`, `openai_compat` | Base URL on your computer or network; tick **Free on a private (LAN) address** for a server that is not on this machine |
| News search (`news_search`) | `brave`, `gnews_rss` | API key (Brave), result count |
| Keyword data (`keyword_provider`) | `dataforseo`, `autocomplete` | Login and password (DataForSEO) |
| Feeds / Article reader | `rss`, `trafilatura` | User agent, timeout |
| Publishing (`publisher`) | `markdown_export`, `http_webhook` | Export folder, or endpoint and signing secret |
| Analytics (`analytics_source`) | `gsc` | Service account or OAuth client, site URL |

> **Safety:** Macy refuses private, loopback, and cloud-metadata addresses. Production addresses must use HTTPS. The one exception is Local AI, which accepts only your own computer or network and refuses public addresses.

**Send to AI on Local AI:** In **Send to AI**, **Local AI app** stays off with **Not set up** until an admin saves the Local AI app (`macy integrations set --port llm_local --plugin ollama --settings '{"base_url": "http://localhost:11434/v1"}' ...`). Then editors can preview, click **Run now**, and review the changes. A local run costs US$ 0 in Macy and never falls back to the paid AI writing model. **Integrated AI** uses the workspace AI writing model; with no AI writing app saved, it uses OpenRouter, which reports the real cost of each call.

</details>

<details>
<summary><strong>Workflow C — Run the weekly cycle (editors)</strong></summary>

**Start a run**
1. Open **Runs**. Click **Run now**.
2. If a run is already queued or running, Studio tells you to wait.
3. The table shows the start time, trigger, status, stage, and cost of each run. While a run is queued or running, the table updates every 5 seconds.

**Gate 1 — Content Ideas**
1. Open **Content Ideas**, or approve and skip ideas directly in the **Ideas** lane on **Home**.
2. Each idea card shows the headline, a short summary, the angle, the keyword, the funnel stage, the source, the date, and a match level (**High**, **Medium**, or **Low**). If Macy cannot confirm the date, the card says so.
3. Click **Why this score?** to see the six criteria (novelty, audience fit, brand fit, competitor gap, trend, urgency), each with a score from 0 to 10 and its evidence.
4. Click **Approve recommended** to approve every idea that Macy recommends for this week. Or tick several ideas and click **Approve selected** or **Skip selected**. Or click the check mark (approve) or the cross (skip) on one card.
5. Keyboard: `J` and `K` move between cards, `A` approves, and `S` skips the card that has focus.
6. After you approve an idea, Macy writes its brief when the workspace has a brand profile. If the brief fails, the idea stays approved.

**Gate 2 — Draft Studio**
1. Open **Draft Studio** and pick a draft card, or click a draft card on **Home**. The list shows 50 drafts; click **Show more** for the next ones.
2. **Read:** The draft opens as an article. A small number after a claim links to its source in **Fact Check**. A `?` marks a claim with no source. The bar at the top shows the status, the quality score, how many facts have a source, and the reading time.
3. **Fact Check:** Each claim shows **Verified source** with a link, or **No source**. Click **Re-verify claims** to check the claims against their sources again. Macy first shows how many claims it will check and what re-checks cost on average, or **Cost unknown**. Click **Re-verify now** to run it; each claim then shows **Supported**, **Contradicted**, or **Can't verify**.
4. **Quality Checklist:** Each check shows **Passed** or **Needs attention**. Click **Ask AI to Fix** for one item. With more than one finding, **Ask AI to fix all** sends every item. The **Send to AI** dialog opens on **Apply the findings**. Choose a target: chat, integrated AI or local AI. Save your edits first: the AI reads the saved draft. Preview the prompt and the cost estimate; the preview makes no AI call. The draft stays the same until you review the changes and click **Accept changes**. Macy then saves them in place on the latest version, with no new version, and the status returns to `draft`. If someone saved the draft after the AI read it, Macy refuses the save. Macy refuses an integrated or local run on an older version. To change one passage, click **Change this passage** on a finding, or select text in the reading view and click **Change selected text**. Send to AI opens on **Make a change I describe** with that passage; click **Whole draft** to change the whole text instead.
   **Images:** When a draft has image slots, the hero image slot shows under the title and each other slot shows where the text marks it. The **Images** tab lists the rest and how many images are delivered. Click **Copy prompt** to take the prompt to your image tool. When you have the image online, paste its `https` address in **Asset delivered (https address)** and click **Save asset**; the draft keeps its status, also after approval. **Edit alt text and prompt** works until the draft is approved. **Send to AI** on a slot asks the AI for a new prompt for that image only; review the prompt diff and click **Accept changes**. The status returns to `draft`.
5. **Edit (optional):** Click **Edit text** to change the **Title**, **Search description**, or **Article body**. Click **Save changes**, then **Quick check (free)** or **Full check**. The quick check runs only the free automatic checks; the full check also runs the paid AI review and score. Click **Back to reading** to close the fields.
6. **Approve or decline:** Click **Approve**, or **Approve & next** to open the next draft that waits for review. A draft that had only the quick check asks first: click **Approve anyway** to approve it without an AI review, or **Cancel**. Or click **Decline**, write an optional note, and click **Decline draft**. The note stays with the decision.
   The bar at the top also shows the cost of the run that wrote the draft and, after publishing, a link to the published page. Viewers see these controls disabled, with the reason. With **Team collaboration** off, only the admin who created the campaign can approve, decline and publish; other members can still edit.
7. **Brief:** Open the **Brief** tab to read the latest brief of the draft's idea. Choose a **Research depth** and click **Regenerate**, or write **Notes for the revision** and click **Revise**. Macy shows the estimated cost first. Click **Create new version** to run it: the new version is added and the old ones stay. **Write draft** writes a new draft from the latest version. If the format of the brief is not installed, choose a **Format** and click **Regenerate**; then write a new draft. If Studio says that the draft was written but it is not on screen, open it from **Drafts**; do not write it again. Viewers see these controls disabled, with the reason.
8. **Publish:** Click **Publish**, then **Yes, publish**. Press `Escape` to cancel. You need a publisher in **Connected Apps**.

   **Sent as draft** means that the destination has the post, but it was not live when it answered. This includes a post that you published as **Live** and the destination scheduled for later.

> **Staging rule:** With `APP_ENV=staging`, Macy always publishes in draft mode.

```mermaid
flowchart LR
    Edit["Save changes"] --> Check["Quick check or Full check"]
    Check -->|pass| Approve["Approve"]
    Check -->|pass| Decline["Decline with note"]
    Check -->|needs changes| Fix["Ask AI to Fix"]
    Fix --> Check
    Approve --> Publish["Publish"]
```

</details>

<details>
<summary><strong>Workflow D — Check a page or a site</strong></summary>

1. Open **Site & SEO Health**.
2. Under **What to check**, pick **This page** or **Whole site (up to 20 pages)**.
3. Paste the address and click **Check page** or **Check site**.
4. A page check shows the **Grade** (`A+` to `F`), the **Top 3 fixes**, and then a meter per category. Errors come before warnings.
5. A site check also shows broken internal links, repeated page titles, and pages with no links to them.

Macy does not check private or local addresses.

</details>

<details>
<summary><strong>Workflow E — Connect an AI tool</strong></summary>

```mermaid
flowchart LR
    Mode{"Remote MCP & AI Connectors on?"}
    Mode -- "No (Solo Pocket)" --> Stdio["Copy macy mcp --transport stdio"]
    Mode -- "Yes (Team)" --> Client{"Client"}
    Client -- "Claude / ChatGPT" --> URL["Paste the connector address"]
    Client -- "Cursor / Antigravity" --> PAT["Create personal token"]
```

1. Click **Connect AI** in the top bar. The drawer shows three numbered steps. Each copy button shows **Copied** when the value is on your clipboard.
2. **Remote access on:** Copy the address for Claude or ChatGPT. For Cursor, Antigravity, or another tool, click **Create personal token** and copy it at once. Click **Revoke** to end a token.
3. **Remote access off:** Copy the command `macy mcp --transport stdio`.
4. Copy a **Starter prompt** to run your first audit or idea review. See [MCP Guide](../MCP.md).

</details>

---

## 4. Verification & Troubleshooting

Check that your workspace works: open **Runs**, click **Run now**, and wait until the status shows **Completed**. **Content Ideas** then shows new ideas.

| Symptom | Cause | Fix |
|---|---|---|
| *No Macy account uses this Google email* | The Google email has no account or invite | Ask an admin for an invite, or sign in with your password |
| Sign-in is blocked after several tries | 5 wrong passwords in 15 minutes | Wait 15 minutes, then try again |
| *Your role cannot do this* | Your role is `viewer`, or the action needs `admin` | Ask an admin to change your role in **Team** |
| *You reached your spending limit* | Spend reached the monthly or per-run cap | Raise the cap in **Campaign**, or wait for the next month |
| Run status shows **Blocked** | A needed app (`llm` or `news_search`) is missing, or the run reached its cap | Add the app in **Connected Apps** and click **Test**, or raise the run cap |
| **Publish** stays off | The draft is not approved, or no publisher is connected | Approve the draft and save a **Publishing** app |
| A screen is missing from the top bar | Its capability is off, or your role does not allow it | Turn the capability on in **Workspace Settings → Features and team** |
| *Destination reported content live while mode is 'draft'* | The CMS or n8n flow published a draft as live | Fix the flow per [n8n CMS Publishing Guide](n8n-publish.md) and publish again |
| *The destination scheduled this post to go live, but Macy asked for a draft* | The CMS or n8n flow planned a date for a draft | Cancel the schedule in the CMS, fix the flow per [n8n CMS Publishing Guide](n8n-publish.md) and publish again |

---

## 5. Expected Cost per Post & Budget Caps

The balanced stack (`anthropic/claude-haiku-5.5` for `research` and `score`, `anthropic/claude-sonnet-5.6` for `brief`, `write`, and `evaluate`) costs about **`$0.18`–`$0.21` per post** with no revision, and about **`$0.35`** with one revision. These costs were measured with `anthropic/claude-sonnet-5.5`; 5.6 has the same list price. See [Operating Modes & Expected Cost per Post](../PRODUCT-OVERVIEW.md#operating-modes--expected-cost-per-post).

| Weekly cadence | Balanced stack | Pro stack (`Opus 5.6` + Brave/DataForSEO) | Suggested cap per run | Suggested monthly cap |
|---|---|---|---|---|
| **1 article / week** | `~$0.80–$1.40 / month` | `~$2.40–$6.00 / month` | `$3.00–$5.00` | `$15.00–$25.00` |
| **2–3 articles / week** | `~$1.60–$4.20 / month` | `~$4.80–$18.00 / month` | `$5.00–$10.00` | `$25.00–$40.00` |
| **5 articles / week** | `~$4.00–$7.00 / month` | `~$12.00–$30.00 / month` | `$10.00–$15.00` | `$50.00–$75.00` |

- **Stage models:** Keep a fast model on `research` and `score`; use a stronger model for `brief`, `write`, and `evaluate`.
- **Agent drafting:** When an AI coding agent writes the article (`macy import-draft`), Macy costs about `$0.04`–`$0.10` per post, or `$0.00` with `deterministic_only=True`.
- **Free checks first:** Macy runs all structure, SEO, and brand checks for `$0.00` before the AI evaluation.
