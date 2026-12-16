# F19 — Admin UI shell and bilingual interface (pt-BR / en-US)

**Status:** Done (M1-02 & M13-02 capability-gated Team & Invites delivered) · **Milestone:** M1, M13 · **Plan items:** M1-02, M13-02 · **ADRs:** 014, 029, 037 · **OpenSpec capability:** `admin-ui`

> **Reference:** [ADR-014](../adr/ADR-014-admin-ui-and-services.md) · [ADR-029](../adr/ADR-029-capability-plugins-and-switchboard.md) · [ADR-037](../adr/ADR-037-team-rbac-and-magic-invites.md) · [M13 Plan](../plans/M13.md)

## User story
As a user, I use the admin interface in Portuguese (Brazil) or English, and my choice is remembered.

## Scope
- In:
  - Streamlit app shell (navigation, workspace header, sign-out);
  - `gettext` helper;
  - Babel extract / update / compile;
  - `locales/pt_BR` and `locales/en_US`;
  - language switch stored in `users.ui_locale`;
  - CI translation-completeness gate;
  - localised dates and numbers.
- Out: translating generated content (that is the campaign locale), right-to-left languages.

## Acceptance criteria
- **AC1** WHEN a user first signs in, THEN the UI language is taken from the browser's `Accept-Language` (pt or en), falling back to pt-BR.
- **AC2** WHEN the user switches language, THEN all labels change immediately, and the choice persists in `users.ui_locale` across sessions.
- **AC3** WHEN a PR adds a UI string without translations in both catalogues, or leaves fuzzy entries, THEN CI fails.
- **AC4** WHEN dates and money are shown, THEN they are formatted for the UI locale (e.g. `03/11/2026` and `R$`-style separators for pt-BR, while amounts stay in USD).
- **AC5** WHEN the UI language differs from the campaign locale, THEN generated content stays in the campaign locale.
- **AC6 (`M13-02`, `ADR-037`)** WHEN `team-collab` is enabled, THEN **Team & Invites** (`pt-BR` / `en-US`) appears in the navigation and `?invite=<token>` renders the Magic Invite redemption view; WHEN `team-collab` is disabled (Solo Pocket default), THEN **Team & Invites** stays hidden.
- **AC8 (`M15-04`, `ADR-036`, `ADR-038`)** WHEN a user opens **Site & SEO Health**, THEN one URL check shows the `A+..F` grade and the **Top 3 fixes**; WHEN a user opens **Connect AI**, THEN the drawer shows the `stdio` command without `remote-mcp`, or the connector URL from `GET /api/v1/mcp/connect`, a personal token, and starter prompts with it. The `J-STUDIO` Playwright journey covers both screens in Team and Solo Pocket mode.
- **AC7 (`M15-03`, `ADR-036`)** WHEN a user opens **Draft Studio**, THEN the editor shows title, search description, and body without YAML frontmatter; the inspector has **Fact Check**, **Quality Checklist**, and **Publish** tabs (since `M17-01`, see AC18: **Publish** moved to the decision bar); and API errors (for example `BUDGET_CAP_EXCEEDED`) show as plain-language banners in `pt-BR` and `en-US`.
- **AC9 (`M16-01`, `ADR-037`, `ADR-038`)** WHEN a user belongs to more than one workspace, THEN the Studio top bar shows a workspace list and a switch reloads Home, Drafts, and Content Ideas; WHEN a workspace role is not `admin` or `editor`, THEN Studio shows `viewer` navigation; WHEN `remote-mcp` is on, THEN the **Connect AI** drawer lists the caller's active personal tokens and **Revoke** ends a token at once.
- **AC10 (`M16-01`, `ADR-029`, `ADR-037`, `ADR-042`)** WHEN an admin opens **Workspace Settings**, THEN Studio shows a capability switchboard (`core-compliance` locked on) that updates the navigation at once, and WHEN `team-collab` is on, a **Team** section to invite (link shown once), revoke invites, change roles, and remove members; every `/api/v1/admin/*` route returns `403` to `editor` and `viewer` through `ACTION_ROLES`.
- **AC11 (`M16-01`, `ADR-014`)** WHEN an admin edits **Campaign** in Workspace Settings, THEN weekdays and a time become a cron line ("Every Monday at 09:00" → `0 9 * * 1`) and a strategy preset (**Growth / SEO**, **Thought Leadership**, **Product-Led**) sets scoring weights that sum to `100`; WHEN the admin edits **Brand Voice**, THEN banned words are chips and `.yaml` import and export stay under **Advanced**.
- **AC12 (`M16-01`, `F04`)** WHEN `editorial-pipeline` is on, THEN **Trusted Sources** in Workspace Settings lists sources with an on/off switch and one form to add or edit a source (domain taken from the address); a duplicate domain is refused with a plain message.
- **AC13 (`M16-02`, `F18`, `ADR-028`)** WHEN `editorial-pipeline` is on, THEN **Runs** shows the run history (start time, trigger, status, stage, cost) and an `admin` or `editor` can click **Run now** for the active campaign (`viewer`: `403`; a second active run: `409`); WHEN `seo-audit` is on, THEN Site & SEO Health has a **Whole site** mode that crawls at most 20 pages (free plan) and shows the grade, broken internal links, repeated titles, and pages with no links to them; WHEN an admin or editor approves an idea in Content Ideas and the workspace has a brand profile, THEN Studio creates the brief, and a brief failure keeps the approval.
- **AC14 (`M16-02`, `F05`, `ADR-031`)** WHEN an admin opens **Connected Apps** in Workspace Settings, THEN Studio offers the `pocket_free`, `local_ollama`, and `pro_cloud` presets, lists each app with a plain status badge (Connected, Could not connect, Not tested) and a **Test** button, and saves an app from its field specs; the API returns `secret_set` booleans and never a secret value or mask, and an empty secret field keeps the saved secret.
- **AC15 (`M16-02`, `F06`)** WHEN an admin adds a webhook in **Webhooks** (Workspace Settings) with an address and the events to send, THEN Studio shows the signing secret once; the webhook list and the delivery log (plain statuses: Waiting, Delivered, Retrying, Gave up) never show it, and the admin can delete a webhook or **Resend** a delivery at once.
- **AC16 (`M16-02`, `ADR-037`, `H1-01`)** WHEN a person opens a Studio `?invite=` link, THEN the join page shows the workspace, email, and role; a signed-in invitee joins at once, a signed-out caller must give a password (new account: sets it; existing account: must match) or use **Continue with Google** with the invited email, and Studio then opens a session for the invitee.
- **AC17 (`M16-02`, `ADR-031`)** WHEN Studio opens on a database with no workspace, THEN it shows the 3-step Onboarding Wizard (Account → Features and apps → Website) instead of sign-in; **Finish setup** calls `POST /api/v1/auth/setup`, which creates the first admin and workspace, applies the preset, seeds the brand from the website when given, and opens a session. After the first workspace exists the route refuses (`403`) and Studio shows sign-in.
- **AC18 (`M17-01`, `ADR-044`, #98)** WHEN a member opens Studio, THEN the top bar shows the screens with waiting counts; **Home** is a Desk of idea and draft cards in lanes with one-click idea decisions; **Content Ideas** shows each idea's summary, source, date, and a **Why this score?** list, with **Approve recommended**, bulk approve and skip, and `J`/`K`/`A`/`S` keys; **Draft Studio** opens in reading mode with numbered source markers, a sticky decision bar (**Approve & next**, **Publish** with a modal confirmation), and **Edit text** for the fields; **Workspace Settings** is a deck of tiles that open one form at a time; colours, type, and spacing come from `web/DESIGN.md`; motion respects reduced motion; and `axe-core` finds no serious or critical violation on the five main views. Quick setup names and descriptions come from the Studio catalogue in both languages, and **Runs** refreshes every 5 seconds while a run is queued or running (`v0.6.0` release check, #97).
- **AC19 (`M18-03`, #117)** WHEN a member opens or reloads a Studio screen, THEN its path (`/ideias`, `/configuracoes/fontes`) opens that screen; unsaved **Campaign** changes survive a tab change and show **Unsaved changes**; **Home** lists sources, brand voice, apps, and the run with the per-run cost limit; **Connected Apps** counts verified apps and shows each state as a word, an icon, a colour, and the last test time; and `<html lang>` follows the UI language.
- **AC20 (`M18-04`, #124)** WHEN a member opens **Connect AI**, THEN it opens as a modal over the current screen: focus moves into it, `Escape` or a click outside closes it, and the screen keeps its state. **Connect AI** warns when the MCP address has another origin than Studio or a `localhost` host. The menu uses short labels, a menu lists the languages, a disabled Campaign **Save** says why, **Sources** marks required fields and shows errors next to them, empty **Ideas** and **Drafts** link to the previous step, and **Features** uses switches that confirm each change.
- **AC21 (`M18-06` S1, #130)** WHEN a member reads a draft in **Draft Studio** on a wide screen, THEN the notes panel stays in view and scrolls on its own. On a narrow screen **Notes (n)** or a citation opens the notes as a drawer, and `Escape`, a click outside or **Close notes** closes it.
- **AC-S13 (`M18-06` S13, #142)** WHEN an admin opens **Settings › Published posts** (`/configuracoes/publicados`), THEN it lists the posts already published and imports a sitemap, optionally reading each page title, and shows how many posts were read, new and updated. **Home** adds the step **Import your published posts** before the run.
- **AC-S14 (`M18-06` S14, #143)** WHEN an `admin` or `editor` opens **Drafts › Import draft**, THEN they paste Markdown, pick the format and optionally **Adapt to this workspace's brand** (with a note that it uses the AI app and the monthly limit); the imported draft opens in Draft Studio. For a `viewer` the button is disabled and says why.
- **AC22 (`M18-06` S10, `F10` AC8, #139)** WHEN an approver opens **Brief options and note** on an idea in Content Ideas, THEN Studio offers research depth, format, funnel stage and a note, with **Approve with options** and **Skip with note**; **Skip the rest (n)** asks for a confirmation that names the count and skips only the ideas of the current run. WHEN the member cannot decide ideas, THEN these controls and Approve/Skip are disabled and show the reason.
- **AC23 (`M18-06` S11, #140)** WHEN an admin opens **Campaign**, THEN the form sets the content language and market, articles per week (1–20), candidate themes per run (5–30), research depth (Shallow, Standard, Deep), auto-widen of the lookback window, image suggestions in briefs, and under **Advanced** the max items per source and CTA intensity per funnel stage. The estimated monthly cost updates as the volume, themes and depth change and is labelled a rough guide at fixed rates; it says **Cost not tracked** when the AI app does not report real costs, and warns when the estimate is above the monthly cap.
- **AC24 (`M18-06` S2, #131)** WHEN a member opens the **Findings** tab, THEN its labels (**Show in text**, **Not found in the text**, severity, reviewer criteria) and the marker names (**Open finding A**) are in the UI locale (`anchors` namespace, `pt-BR` and `en-US`).
- **AC25 (`M18-06` S12, `F18` AC7, #141)** WHEN an `editor` or `admin` opens **Runs**, THEN **Run options** offers ideas to find, research depth and days to look back with **Run with options**, and a failed or blocked run shows **Re-run research** or **Re-run scoring**; a `viewer` sees neither.
- **AC26 (`M18-06` S6, `F15` AC10–AC11, #135)** WHEN a member opens a draft in **Draft Studio**, THEN the sticky bar shows the run and draft cost and, once published, a link to the published URL with its date; a draft back in `draft` offers **Quick check (free)** next to **Full check**; a draft ready for review offers **Decline** with an optional note; the Fact Check tab offers **Re-verify claims**, which first asks with the claim count and the cost (or **Cost unknown** / **Cost not tracked**). WHEN the member is a viewer, THEN the Decline, Quick check, Full check and Re-verify controls (and Approve) are disabled and show the reason. A draft in `pass` with no quality score shows **Quick check only — no AI review**.
- **AC27 (`M18-06` S16, #145)** WHEN an admin opens **Brand Voice**, THEN the form also edits the brand name, target reader, website domain, claims never to make and call-to-action rules (one per line; a blank field is saved as not set). **Sources** has **Check all** with one result per source (`F04` AC8). **Site & SEO Health › Advanced** offers external links for a page and max pages for a site (Studio offers 1–20; the API allows up to 200). The Publish confirm dialog offers draft or live (`F16` AC7).
- **AC28 (`M18-06` S3a, #132)** WHEN Studio opens Send to AI on a draft, THEN one API call (`POST /api/v1/drafts/{id}/ai-actions/preview`) gives the dialog everything it shows before sending: the prompt to copy, the estimate with its basis (**from n earlier calls**, **unknown** or **Cost not tracked**) and the monthly budget left. The dialog itself is S3b.

## Data
`users.ui_locale`

## Interfaces
- `ui.i18n._()`
- `services.set_ui_locale()`

## Tests
| Seam | Test | E2E |
|---|---|---|
| CI | Babel statistics check (0 untranslated / fuzzy) | — |
| services | Persist locale | — |
| UI | Switch pt-BR ↔ en-US, reload, still switched | **J1** |
| UI | Reload a screen path, keep unsaved Campaign changes, readiness checklist | **J-STUDIO** (`test_j_studio_m18_03_ux_review_fixes`) |
| UI | Connect AI modal and MCP warning, short menu, language menu, form feedback, switches | **J-STUDIO** (`test_j_studio_m18_04_feedback_and_clarity`) |

## Dependencies
F01
