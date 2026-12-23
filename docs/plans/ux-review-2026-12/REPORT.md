# UX Review 2026-12: Report

This report lists what slows, misleads or stops a person in Macy Studio. Each finding has evidence from a real browser and a proposed fix.

> **Reference:** Issue #279 · [Critical journeys](JOURNEYS.md) · [`web/DESIGN.md`](../../../web/DESIGN.md) · [ADR-044](../../adr/ADR-044-open-design-system-design-md.md) (reading-first) · [ADR-037](../../adr/ADR-037-team-rbac-and-magic-invites.md) (roles) · [F19](../../features/F19-admin-ui-i18n.md) · [User Guide](../../guides/user-guide.md)

## Quick Summary

- **Result:** 50 findings: 5 of severity 4, 17 of severity 3, 25 of severity 2 and 3 of severity 1.
- **Main risk:** Work disappears or goes out wrong. Drafts leave every list, unsaved text goes away, and **Approve** uses the old text (from code).
- **Main surprise:** **Approve** publishes the draft when a publisher is connected, and the bar does not say so.
- **What works well:** The workspace strip, visible focus rings, body text contrast, the Campaign save pattern and the full-page load error.
- **Dark theme:** Not now. See [Dark theme](#dark-theme).

```mermaid
flowchart LR
    I["Ideas: UX-10, UX-11"] --> W["Writing: UX-02"]
    W --> R["Your review: UX-05, UX-03, UX-49"]
    R --> P["Published: UX-01, UX-43, UX-50"]
    H["First start: UX-04"] --> I
```

## Top ten for the owner to rank

| Order | Finding | Title | Severity | Journey | Owner's rank |
|---|---|---|---|---|---|
| 1 | UX-01 | Approve also publishes | 4 | J2 | |
| 2 | UX-49 | Approve ignores unsaved edits (from code) | 4 | J2 | |
| 3 | UX-02 | Drafts vanish from every list | 4 | J2, J3 | |
| 4 | UX-03 | Unsaved draft text is lost without a warning | 4 | J2 | |
| 5 | UX-04 | First Run now fails in silence | 4 | J1 | |
| 6 | UX-05 | The decision bar hides under the header | 3 | J2 | |
| 7 | UX-06 | A failed load looks like an empty workspace | 3 | J1, J2 | |
| 8 | UX-43 | Draft-mode posts read as published | 3 | J2 | |
| 9 | UX-11 | Scores read as failure and cannot be compared | 3 | J2 | |
| 10 | UX-10 | Content Ideas has no sorting, grouping or filter | 3 | J2 | |

The order puts severity 4 first, then the problems that touch the weekly routine and two of the owner's points. Rank UX-50 together with UX-43: both hide what happened to a post. UX-19 is in the blocking group because the fix is small and protects the text. It is not in the top ten because it needs a broken paste, and the dialog shows the damage first.

Ids are fixed names. They do not follow the order, because a later review added two findings and changed the severity of UX-43, UX-44 and UX-47.

## How the review was done

- **Build:** `dev` at commit `5546184`, served on a throwaway stack with demo data only.
- **Browser:** Chromium at 1280 × 800 and 375 × 812, light theme, pt-BR and en-US. Extra passes ran at 320 px and at 200% zoom (640 × 400).
- **Accounts:** Test accounts for admin, editor, viewer, a one-workspace admin and an admin of nine workspaces.
- **Checks:** Nielsen's ten heuristics (H1 to H10), WCAG 2.1 AA and `web/DESIGN.md`. Contrast was measured. `axe` ran on sign-in, join, the first two first-run steps, dialogs, the Brief tab, the phone notes, Connect AI, import and SEO.
- **Errors and loading:** The browser simulated failed and slow server answers.
- **Severity:** 0 no problem, 1 cosmetic, 2 minor, 3 major, 4 blocks or harms the journey.
- **Mark:** "From code, not seen" shows a statement that the browser did not confirm.

`axe` found only missing page landmarks on sign-in, join and first run. The other checked states had no violations. This review did not run `axe` again on Home, Ideas, Drafts, Runs or Settings. `axe` did not catch the faint placeholders (UX-38) or the incomplete tabs (UX-39). Checks by hand found them.

## The owner's four points

1. **Field layout and flow are unclear: confirmed.** UX-31 covers the field layout. UX-32 and UX-28 cover forms that open out of view. UX-07 and UX-21 cover Draft Studio.
2. **Card transitions could be reused: confirmed.** UX-37 lists where motion runs and where it stops. Ideas need a detail view first.
3. **Match scores all come in low: the presentation makes it worse.** UX-11 describes the screen. A total of 80 or more shows "High", 55 to 79 shows "Medium", and less shows "Low" in red. The scoring guide in `prompts/score.md` gives a 5.0 example for each mark, such as "Incremental update". We read this as an ordinary topic, so an ordinary idea lands near 50 and shows red. The scoring itself needs an engine investigation. It is computed in `engine/strategy/score.py` and `engine/contracts.py`.
4. **Content Ideas has no sorting or grouping: confirmed.** See UX-10, UX-24 and UX-26.

## Findings

### Severity 4: stops or harms the journey

#### UX-01 Approve also publishes

- **Where:** Draft Studio, ready for review · Editor · en-US · 1280 · journey J2
- **What happens:** **Approve** and **Approve & next** send the draft to the connected publisher at once. The bar shows a separate, disabled **Publish** button, so approval looks like a safe step. Only the dialog for a draft without AI review says it: "approving it publishes it when a publisher is connected". After one click on **Approve**, a draft with a quality score of 86 opened no dialog and the bar read "Published 12/23/2026". The specification asks for this: [F15](../../features/F15-draft-review-gate.md) AC3 and [F16](../../features/F16-publishing.md) AC1. Both real publishers send a non-public draft by default. The post becomes public at once only when the publisher mode is `live`. UX-43 covers the wrong word for a draft-mode post. The user guide describes **Publish** as a separate, confirmed step.
- **Why it matters:** H1 visibility, H5 error prevention. In `live` mode the post is public after one click.
- **Evidence:** [draft-ready-1280-en](screens/draft-ready-1280-en.jpg) · [draft-approve-published-1280-en](screens/draft-approve-published-1280-en.jpg)
- **Fix:** The owner chooses one. (a) Rename the button to **Approve and publish** when a publisher is connected: Studio only. (b) Rename it and ask for confirmation: amends [F15](../../features/F15-draft-review-gate.md) AC10, which keeps one-click approval for a scored draft. (c) Stop the automatic publish: amends [F15](../../features/F15-draft-review-gate.md) AC3 and [F16](../../features/F16-publishing.md) AC1.

#### UX-02 Drafts vanish from every list

- **Where:** Drafts, Home · Editor, admin · both · 1280, 375 · journey J2, J3
- **What happens:** A draft that needs a quality check, needs changes or did not pass is in no list. Save an edit, accept an AI proposal or import a weak draft, and the draft disappears. Drafts went from five titles to four after one saved edit. Home **Writing** shows 0 and "Nothing being written." Only the direct address opens the draft.
- **Why it matters:** H1 visibility, H3 user control. The person thinks the work is lost.
- **Evidence:** [drafts-after-edit-1280-en](screens/drafts-after-edit-1280-en.jpg) · [import-done-1280-pt](screens/import-done-1280-pt.jpg)
- **Fix:** Return every open status from the drafts list, but only the latest revision per idea. Handle the 30-item limit, so that old work does not fall off again. Show the drafts in **Writing** and in a "Needs work" group on Drafts.

#### UX-49 Approve ignores unsaved edits

- **Where:** Draft Studio, unsaved text · Admin, editor · both · all sizes · journey J2
- **What happens:** From code, not seen. **Approve** stays active while the editor holds unsaved text, also after **Back to reading**. It sends only the decision. Macy approves the old saved text, and publishes it when a publisher is connected. The new status then reloads the editor, and the edit is lost.
- **Why it matters:** H5 error prevention. The wrong text goes out under the person's approval.
- **Evidence:** From code, not seen: `web/src/pages/DraftStudio.tsx` disables **Approve** by role only and gives the unsaved flag to **Send to AI** only. `web/src/App.tsx` sends `{decision}` and remounts the editor when the status changes.
- **Fix:** While unsaved text exists, block every action that changes the status: **Approve**, **Approve & next**, **Decline**, **Publish**, **Quick check** and **Full check**. Show the reason "Save or discard your edit first".

#### UX-03 Unsaved draft text is lost without a warning

- **Where:** Draft Studio, editing · Editor · en-US · 1280 · journey J2
- **What happens:** Change the title, then open Home or reload the page. No dialog opens and the text is gone. The editor never says "Unsaved changes". **Back to reading** shows the old text with no hint that an edit waits.
- **Why it matters:** H5 error prevention, H1 visibility.
- **Evidence:** [draft-unsaved-reading-1280-en](screens/draft-unsaved-reading-1280-en.jpg)
- **Fix:** Reuse the "Unsaved changes" hint from Campaign. Ask before a person leaves with unsaved text.

#### UX-04 First Run now fails in silence

- **Where:** Home, no campaign · Admin · both · 1280 · journey J1
- **What happens:** The first-run card offers **Run now** when no campaign exists. The server answers "Set up a campaign in Settings before you start a run." Home shows nothing: the page looks the same before and after the click. The four steps on the card do not name the campaign. A link beside the button opens the Campaign panel, but its name is "Set the cost limit per run". The Runs screen shows the message.
- **Why it matters:** H9 help with errors, H1 visibility. The first journey stops here.
- **Evidence:** [home-run-no-campaign-1280-pt](screens/home-run-no-campaign-1280-pt.jpg) · [runs-no-campaign-1280-en](screens/runs-no-campaign-1280-en.jpg)
- **Fix:** Show run errors on Home. Add "Set up the campaign" as the first step and keep **Run now** disabled with that reason.

### Severity 3: major problem

#### UX-05 The decision bar hides under the header

- **Where:** Draft Studio, scrolled · All · both · 1280, 375, 200% zoom · journey J2
- **What happens:** The bar sticks 8 px from the top, below a 99 px header with a higher layer. At 1280 px with the workspace strip, the two-row bar is hidden after a scroll, apart from about 2 px. At 375 px its status rows are hidden. Header and bar cover 254 of 812 px for a published draft and 295 px for one that is ready. At 200% zoom they cover 33% to 50% of the height, by draft status. The 200% image shows a demo draft that was published once and reopened, so it shows both a link and **Aprovar**.
- **Why it matters:** H7 efficiency; `web/DESIGN.md` calls it the sticky decision bar.
- **Evidence:** [draft-scrolled-1280-pt](screens/draft-scrolled-1280-pt.jpg) · [draft-scrolled-375-pt](screens/draft-scrolled-375-pt.jpg) · [draft-zoom-200-pt](screens/draft-zoom-200-pt.jpg)
- **Fix:** Offset the bar by the header height. On phones keep the status, both cost amounts in shorter words and **Approve** visible, and put the other actions in a menu. To hide an amount would amend [F15](../../features/F15-draft-review-gate.md) AC11 and [F19](../../features/F19-admin-ui-i18n.md) AC26.

#### UX-06 A failed load looks like an empty workspace

- **Where:** Runs, Settings panels · Admin · en-US · 1280 · journey J1, J2
- **What happens:** When one list fails to load (simulated), Runs shows "No runs yet." Settings shows "0 sources", "0 published posts", "No brand voice yet" and "0 of 0 verified". No message appears. One failed Settings request also empties the panels that load after it. Ideas and Drafts do show a retry banner, but the empty text stays below it. While a list loads, it shows the same empty text or zeros. A failure of every request is handled well: "Could not open…" with **Try again**. Brand may be fixed by #289; the Campaign retry may be fixed by #290.
- **Why it matters:** H1 visibility, H9 errors. An admin can enter everything again.
- **Evidence:** [runs-load-failed-1280-en](screens/runs-load-failed-1280-en.jpg) · [sources-load-failed-1280-en](screens/sources-load-failed-1280-en.jpg)
- **Fix:** Give each list three states: loading, failed with **Try again**, empty.

#### UX-07 Forms and diffs come before the article

- **Where:** Draft Studio, reading · Admin, editor · both · 1280, 375 · journey J2
- **What happens:** With two AI proposals, full-text diffs open above the article. The title starts 2,300 px down at 1280 px and 5,155 px down at 375 px. Without proposals, the hero image card with its prompt and address field sits between title and text.
- **Why it matters:** `web/DESIGN.md`: fields are secondary and read mode is the default. H8 minimalist design.
- **Evidence:** [draft-proposals-1280-en](screens/draft-proposals-1280-en.jpg) · [draft-proposals-375-pt](screens/draft-proposals-375-pt.jpg) · [draft-ready-1280-en](screens/draft-ready-1280-en.jpg)
- **Fix:** Keep the proposals above the text, but fold each one and show only changed lines. Keep the hero image under the title, as [F19](../../features/F19-admin-ui-i18n.md) AC32 asks, and fold only its fields. To move the image form to the **Images** tab would amend AC32.

#### UX-08 Viewers can click Approve and Skip on Home

- **Where:** Home · Viewer · en-US · 1280 · journey J6
- **What happens:** Both buttons are active. The click ends with "You do not have permission to perform this action." Content Ideas disables the same buttons.
- **Why it matters:** H5 error prevention, H4 consistency.
- **Evidence:** [home-viewer-approve-1280-en](screens/home-viewer-approve-1280-en.jpg)
- **Fix:** Disable them on Home with the reason in visible text, as on Content Ideas.

#### UX-09 Viewers can edit a whole draft but cannot save it

- **Where:** Draft Studio, editing · Viewer · en-US · 1280 · journey J6
- **What happens:** **Edit text** opens active fields and **Save changes** is active. The save fails: "Your role cannot do this. Ask a workspace admin to verify your workspace access and role." The message appears above the visible area. The bar then says "Your edit needs a new quality check before approval.", which is false. **Publish** is also active for a viewer on a published draft, and the server refuses it. The user guide says that viewers see these controls disabled.
- **Why it matters:** H5 error prevention.
- **Evidence:** [draft-viewer-edit-1280-en](screens/draft-viewer-edit-1280-en.jpg)
- **Fix:** Disable **Edit text** and **Publish** for viewers and show the reason.

#### UX-10 Content Ideas has no sorting, grouping or filter

- **Where:** Content Ideas, 28 to 30 ideas · All · both · 1280, 375 · journey J2
- **What happens:** No sort, group, filter or search control exists. The page is 3,620 px high at 1280 px and 9,366 px at 375 px. The order is the rank, but no text says so.
- **Why it matters:** H7 efficiency, H6 recognition. Owner point 4.
- **Evidence:** [ideas-1280-pt](screens/ideas-1280-pt.jpg) · [ideas-375-en](screens/ideas-375-en.jpg)
- **Fix:** Add one row: sort (match, date), group (stage, source, run) and a filter for the match level.

#### UX-11 Scores read as failure and cannot be compared

- **Where:** Content Ideas, Home · All · both · 1280, 375 · journey J2
- **What happens:** 24 of 28 demo ideas show a red **Low match** chip and four show **Medium**. Red also means "failed" and "declined". The total is not on the card or under **Why this score?**, which lists six marks out of 10. Nothing explains the limits (80 and 55). Demo scores were set by hand, so this shows the presentation and not the real spread.
- **Why it matters:** H2 match with the real world, H6 recognition. Owner point 3.
- **Evidence:** [ideas-1280-pt](screens/ideas-1280-pt.jpg) · [ideas-why-score-1280-pt](screens/ideas-why-score-1280-pt.jpg)
- **Fix:** Show the total and what it means. Keep red for failures. Use ranks inside the run ("Top 5 of 28") until the scale is checked.

#### UX-12 Decisions drop the keyboard focus

- **Where:** Ideas, Draft Studio, dialogs, Connect AI · Editor · both · 1280 · journey J2, J6
- **What happens:** After Skip, Approve, Publish, Accept or Discard, the focus goes to the page body. The same happens when Escape closes the Decline dialog or Connect AI. A keyboard user starts again at the workspace strip: the sixth idea is about 48 Tab stops away. **Send to AI** returns the focus correctly.
- **Why it matters:** WCAG 2.4.3 Focus Order.
- **Evidence:** Text: the active element is `BODY` after each action.
- **Fix:** Move focus to the next card or to the page title. Return it to the button that opened the dialog.

#### UX-13 Decisions give no confirmation and no undo

- **Where:** Ideas, Home, Draft Studio · Editor · both · 1280 · journey J2
- **What happens:** After Approve, Skip, Publish or Decline no message appears and no live region speaks. An approved idea leaves Ideas, and **Writing** still shows 0. Skip has no undo.
- **Why it matters:** H1 visibility, H3 user control. WCAG 4.1.3 Status Messages.
- **Evidence:** Text: no status or alert text after each action; **Writing** "0" and "Nothing being written."
- **Fix:** Show one short message with **Undo** for Skip and a link to the brief for Approve.

#### UX-14 A blocked or failed run gives no reason

- **Where:** Runs · Admin, editor · both · 1280, 375 · journey J2
- **What happens:** Rows show "Bloqueada" or "Falhou" and a cost. The server sends the reason (spend cap reached, time-out) but the screen does not show it. The status is plain text with no chip.
- **Why it matters:** H9 errors, H4 consistency: drafts and ideas show their status in a chip.
- **Evidence:** [runs-1280-pt](screens/runs-1280-pt.jpg)
- **Fix:** Show the reason and one next step under the status. Use the status chip.

#### UX-50 A failed publish is silent

- **Where:** Draft Studio, after Approve or Publish · Admin, editor · both · all sizes · journey J2
- **What happens:** From code, not seen. When the publisher refuses the post, the server records the failure and answers as a success. Studio shows no error. The draft stays "Approved" with no reason, or "Published" when a second publish fails, and nobody learns that the post did not go out.
- **Why it matters:** H1 visibility, H9 errors. It breaks step 6 of J2: "Publish, and see the result."
- **Evidence:** From code, not seen: `_execute_publish_draft` in `engine/services.py` turns the error into a normal result with status `failed`. `web/src/pages/DraftStudio.tsx` reads the publication only when its status is `published`.
- **Fix:** Show "Publishing failed" with a plain reason, not the stored publisher error, and **Try again** in the bar. Mark the draft in its list.

#### UX-15 Tables are cut off on phones

- **Where:** Runs, Webhooks · All · both · 375, 320 · journey J2, J6
- **What happens:** The Runs page is 509 px wide on a 375 px screen, so the re-run buttons are off screen. Webhooks is 433 px wide. At 320 px, Features and team is 361 px wide.
- **Why it matters:** WCAG 1.4.10 Reflow, except for true data tables. The whole page moves, not the table.
- **Evidence:** [runs-375-en](screens/runs-375-en.jpg)
- **Fix:** Show each row as a card below 640 px.

#### UX-16 Settings errors show raw code text, out of view

- **Where:** Brand, Campaign · Admin · en-US · 1280 · journey J1
- **What happens:** An empty voice shows "1 validation error for BrandProfile voice Value error, Field 'voice' must not be empty" plus a link to a developer site. It appears 308 px above the visible area, so the person sees nothing. Campaign shows "run_cap_usd must be less than or equal to monthly_cap_usd".
- **Why it matters:** H9 errors, H2 real-world words. WCAG 3.3.1 Error Identification.
- **Evidence:** [settings-brand-error-1280-en](screens/settings-brand-error-1280-en.jpg). The image shows no error, and that is the point: the message is above the view. Its text was read from the page.
- **Fix:** Write field errors in plain words next to the field and move the focus there.

#### UX-17 Settings lose unsaved text and do not confirm a save

- **Where:** Brand, Sources, Apps · Admin · en-US · 1280 · journey J1
- **What happens:** New brand text is gone after a click on another tile, with no warning. **Save brand** ends with no message. Campaign does both well: "Unsaved changes", then "Nothing to save." Brand was tested; Sources and Apps are from code, not seen.
- **Why it matters:** H1 visibility, H4 consistency.
- **Evidence:** Text: the old voice returns after a tile switch; no status text after **Save brand**.
- **Fix:** Use the Campaign save pattern in every panel.

#### UX-18 Removals act at once

- **Where:** Features and team, Webhooks, Connect AI · Admin · en-US · 1280 · journey J1, J4
- **What happens:** **Remove** (a member), **Delete** (a webhook), **Revoke** (a token) and the feature switches act on one click. No dialog, no undo. **Remove** and **Revoke** are small underlined words. Turning off Editorial Pipeline removes Ideas and Runs from the menu.
- **Why it matters:** H5 error prevention, H3 user control.
- **Evidence:** Text: no dialog opened for any of the four actions.
- **Fix:** Ask once and name the object: "Remove viewer@… from this workspace?"

#### UX-19 A broken AI answer becomes the article

- **Where:** Send to AI, open chat · Editor · en-US · 1280 · journey J4
- **What happens:** Paste `{bad json` and click **Show changes**. The dialog offers to replace the whole article with those characters, and **Accept changes** is active. The dialog lists "Sourced claims the answer removes", but does not say that the answer is broken. Escape closes the dialog and discards the pasted answer.
- **Why it matters:** H5 error prevention.
- **Evidence:** [draft-bad-paste-1280-en](screens/draft-bad-paste-1280-en.jpg). **Accept changes** is below the visible part of the dialog; its state was read from the page.
- **Fix:** Refuse text that starts as JSON but does not parse. Warn when most of the text goes away. Keep the paste.

#### UX-43 Draft-mode posts read as published

- **Where:** Draft Studio, after approval · Editor · en-US · 1280 · journey J2
- **What happens:** The test publisher saved the post in draft mode, which the publish dialog calls "Draft (not public)". The bar still reads "Published" with a date. From code, not seen: draft mode is the default of both real publishers, so this is the normal result of **Approve** (UX-01).
- **Why it matters:** H1 visibility, H2 real-world words.
- **Evidence:** [draft-approve-published-1280-en](screens/draft-approve-published-1280-en.jpg). The stored publication has mode `draft`.
- **Fix:** Show "Saved as a draft at the destination" for this mode.

### Severity 2: minor problem

#### UX-20 "Needs changes" does not say where the reason is

- **Where:** Draft Studio after a check · Editor · both · 1280 · journey J2, J3
- **What happens:** After a quick check the bar shows "Needs changes" and "Quality –". It offers a disabled **Publish**, **Send to AI** and **Edit text**. The reasons are in the **Findings** tab, but the notes open on **Fact Check**. Nothing says that a saved edit brings the check back.
- **Why it matters:** H9 errors, H6 recognition.
- **Evidence:** [draft-quick-check-1280-en](screens/draft-quick-check-1280-en.jpg) · [import-done-1280-pt](screens/import-done-1280-pt.jpg)
- **Fix:** Open **Findings** first and name the first cause in the bar. Keep a **Check again** button.

#### UX-21 The decision bar is crowded

- **Where:** Draft Studio · Editor · both · 1280, 375 · journey J2
- **What happens:** Up to six buttons and five facts sit in the bar. **Approve** and **Approve & next** sit side by side. At 375 px the buttons take three rows. The cost reads "Run $0.00, including $0.00 of re-checks on this draft".
- **Why it matters:** H8 minimalist design. `web/DESIGN.md`: one primary button per screen.
- **Evidence:** [draft-ready-1280-en](screens/draft-ready-1280-en.jpg) · [draft-proposals-375-pt](screens/draft-proposals-375-pt.jpg)
- **Fix:** Show **Approve & next** as the only primary. Put AI and edit in a menu, and shorten the cost wording, but keep both amounts. To remove an amount from the bar would amend [F15](../../features/F15-draft-review-gate.md) AC11 and [F19](../../features/F19-admin-ui-i18n.md) AC26.

#### UX-22 Reasons for disabled controls are hidden or wrong

- **Where:** Draft Studio, Ideas, Home · Viewer · en-US · 1280, 375 · journey J6
- **What happens:** In the decision bar the reason is only in a hover text, so a phone never shows it. The image cards do show it as text. Ideas says "Only the campaign owner decides ideas. With Team collaboration on, admins and editors decide too.", which does not name the viewer role. Home tells a viewer "Waiting for you: 30 ideas and 2 drafts."
- **Why it matters:** H1 visibility, H2 real-world words. WCAG 1.4.13 does not cover a `title`.
- **Evidence:** [home-viewer-approve-1280-en](screens/home-viewer-approve-1280-en.jpg)
- **Fix:** Write "Viewers read only. Ask an admin for the editor role." once, in visible text.

#### UX-23 Settings address shows Home to a viewer

- **Where:** Settings · Viewer · en-US · 1280 · journey J6
- **What happens:** `/configuracoes` opens Home under the settings address. No text explains why.
- **Why it matters:** H1 visibility.
- **Evidence:** Text: the page title reads "Your desk" at `/configuracoes`.
- **Fix:** Say that only admins change settings and link to Home.

#### UX-24 Recommended and covered ideas are not marked

- **Where:** Content Ideas · All · both · 1280 · journey J2
- **What happens:** **Approve recommended (4)** does not say which four. Five demo ideas match published posts, and no card says so, although the server marks them. Demo ideas were seeded. In a real run Macy drops such ideas before it scores them, so this appears when a similar post arrives later.
- **Why it matters:** H1 visibility, H6 recognition.
- **Evidence:** [ideas-1280-pt](screens/ideas-1280-pt.jpg)
- **Fix:** Add a "Recommended" chip and a "Similar post exists" chip.

#### UX-25 Long idea titles are cut

- **Where:** Content Ideas, Home · All · both · 1280, 375 · journey J2
- **What happens:** Titles stop after two lines on Ideas and on Home. Four of 28 are cut on Ideas. No control or hover text shows the rest. An idea card on Home does not open.
- **Why it matters:** H6 recognition. `web/DESIGN.md`: a click on a card opens its detail.
- **Evidence:** [ideas-1280-pt](screens/ideas-1280-pt.jpg) · [home-1280-pt](screens/home-1280-pt.jpg)
- **Fix:** Show full titles on Ideas. Make the Home card open the idea.

#### UX-26 Skip the rest sits beside the main action

- **Where:** Content Ideas · Editor · both · 1280, 375 · journey J2
- **What happens:** A red **Pular o resto (28)** touches the primary button. It cannot be undone and uses the browser's own dialog. **Approve selected** and the other bulk buttons stay at the top while the person scrolls far below.
- **Why it matters:** H5 error prevention, H7 efficiency.
- **Evidence:** [ideas-1280-pt](screens/ideas-1280-pt.jpg) · [ideas-375-en](screens/ideas-375-en.jpg)
- **Fix:** Move it to the end of the list. Keep a sticky bar while cards are selected.

#### UX-27 Raw codes and mixed languages

- **Where:** Runs, Ideas, Sources, Apps, Import · All · pt-BR · 1280 · journey J1, J2
- **What happens:** Portuguese screens show "report", "research", "score", "Etapa: tofu", "news", "management", "gnews_rss" and "trafilatura". The word "workspace" mixes with "espaço de trabalho". Import offers "blog-short". The checklist shows "Json ld valid".
- **Why it matters:** H2 real-world words. WCAG 3.1.2 Language of Parts.
- **Evidence:** [runs-1280-pt](screens/runs-1280-pt.jpg) · [ideas-1280-pt](screens/ideas-1280-pt.jpg) · [settings-apps-1280-pt](screens/settings-apps-1280-pt.jpg). The source roles were read in Portuguese, but only the English image shows them: [settings-source-edit-1280-en](screens/settings-source-edit-1280-en.jpg)
- **Fix:** Translate stages, roles, formats and app names. Choose one word for workspace.

#### UX-28 Phone settings open below eight tiles

- **Where:** Settings · Admin · en-US · 375 · journey J1
- **What happens:** A tap on a tile opens its panel about 810 px down, below the last tile. The screen looks unchanged apart from a blue edge.
- **Why it matters:** H1 visibility.
- **Evidence:** [settings-sources-375-en](screens/settings-sources-375-en.jpg)
- **Fix:** On phones, show the panel alone with a **Back** button, or open it under its tile.

#### UX-29 Phone menu hides three or four screens

- **Where:** Top bar · All · both · 375 · journey J2, J5
- **What happens:** Only Home, Ideas and Drafts are whole. Runs, SEO, Connect AI and Settings need a sideways scroll. Viewers have no Settings tab. The Settings tab ends at 702 px. The menu's name for screen readers is "Main navigation" in Portuguese too.
- **Why it matters:** H6 recognition. WCAG 3.1.2.
- **Evidence:** [ideas-375-en](screens/ideas-375-en.jpg)
- **Fix:** Stay inside the top bar: show icons without labels on phones, or a visible **More** button. Translate the name. A bottom bar would need a change to the Layout section of `web/DESIGN.md` and to [F19](../../features/F19-admin-ui-i18n.md) AC18.

#### UX-30 Every page has the same title

- **Where:** All · All · both · 1280 · journey J5
- **What happens:** The browser tab always reads "Macy Studio". Draft Studio has two level-one headings: the workspace and the article.
- **Why it matters:** WCAG 2.4.2 Page Titled.
- **Evidence:** Text: `document.title` is "Macy Studio" on each screen.
- **Fix:** Set "Ideas · Workspace · Macy". Keep the level-one heading for the page.

#### UX-31 Settings fields have no clear layout

- **Where:** Campaign, Brand, Apps, Sources · Admin · both · 1280 · journey J1
- **What happens:** Campaign puts label and field on one line, so inputs start at different points. Brand and Apps stretch short fields to 1,180 px. Panel titles have two sizes, inputs are pill-shaped, and buttons have two shapes. Sources and Apps always show an open form below the list.
- **Why it matters:** H4 consistency, H8 minimalist design. `web/DESIGN.md`: 6 px inputs, no form until asked. Owner point 1.
- **Evidence:** [settings-campaign-1280-en](screens/settings-campaign-1280-en.jpg) · [settings-apps-1280-pt](screens/settings-apps-1280-pt.jpg) · [settings-brand-error-1280-en](screens/settings-brand-error-1280-en.jpg)
- **Fix:** One form pattern: label above, 6 px corners, width by content, groups with titles (Schedule, Budget, Research). Open the form with **Add**.

#### UX-32 Edit changes a form that is off screen

- **Where:** Trusted Sources · Admin · en-US · 1280 · journey J1
- **What happens:** A click on **Edit** fills the form at 825 px, below the visible area. The focus stays on **Edit**. The page looks unchanged.
- **Why it matters:** H1 visibility.
- **Evidence:** [settings-source-edit-1280-en](screens/settings-source-edit-1280-en.jpg)
- **Fix:** Open the form in the row and move the focus to its first field.

#### UX-33 Sign-in misses labels, language and error speech

- **Where:** Sign-in · Signed out · both · 1280, 375 · journey J1
- **What happens:** E-mail and password have only placeholders, at 3.22:1 contrast. The error "Email or password is incorrect." is English on the Portuguese page and is not announced. No language menu and no help for a lost password exist.
- **Why it matters:** WCAG 1.4.3, 3.3.2, 4.1.3, 3.1.2.
- **Evidence:** [sign-in-error-1280-pt](screens/sign-in-error-1280-pt.jpg)
- **Fix:** Add visible labels, an announced and translated error, the language menu and "Ask your admin for a new invite".

#### UX-34 The sign-in form flashes for signed-in people

- **Where:** Start · All · both · 1280 · journey J2
- **What happens:** While the session loads, the page shows the full sign-in form. With a 2.5 s delay a person can start to type a password.
- **Why it matters:** H1 visibility.
- **Evidence:** [sign-in-flash-1280-pt](screens/sign-in-flash-1280-pt.jpg)
- **Fix:** Show a neutral loading state until the session answer arrives.

#### UX-35 A bad invite link is a dead end

- **Where:** Join · Signed out · en-US · 375 · journey J6
- **What happens:** The page shows one line: "Invalid or unknown invite token". No heading, link or next step exists.
- **Why it matters:** H9 errors.
- **Evidence:** [join-bad-link-375-en](screens/join-bad-link-375-en.jpg)
- **Fix:** Say "This invite does not work. Ask your admin for a new one." and link to sign-in.

#### UX-36 A bad draft link opens the list in silence

- **Where:** Drafts · All · both · 1280 · journey J2
- **What happens:** An unknown or failed draft address opens Drafts and changes the address. No message appears. While a draft loads, the Drafts list shows with no sign of loading.
- **Why it matters:** H1 visibility, H9 errors.
- **Evidence:** Text: `/rascunhos/abc` shows "Drafts to review" and no alert.
- **Fix:** Show "This draft did not open" with **Try again**.

#### UX-37 Card transitions are used in part

- **Where:** Ideas, workspace strip, Drafts · All · pt-BR · 1280, motion on · journey J2, J5
- **What happens:** Screen changes and Settings tiles run a transition. The code names draft cards so that they grow into the article title. Opening an idea's details or changing workspace has no transition. An idea has no detail view to grow into.
- **Why it matters:** `web/DESIGN.md`: motion explains change. Owner point 2.
- **Evidence:** Text: the transition counter rises on tabs and tiles, not on idea details or workspaces.
- **Fix:** Give ideas a detail view and reuse the card motion. Move an approved idea to **Writing**.

#### UX-38 Input borders and placeholders are too faint

- **Where:** All forms · All · both · 1280 · journey All
- **What happens:** Input borders measure 1.22 to 1.64:1 against their background. Placeholders measure 2.70 to 3.22:1. All other text passed 4.5:1; only disabled buttons were lower, and the rule excludes them.
- **Why it matters:** WCAG 1.4.11 (3:1) and 1.4.3 (4.5:1).
- **Evidence:** [settings-apps-1280-pt](screens/settings-apps-1280-pt.jpg) · [sign-in-error-1280-pt](screens/sign-in-error-1280-pt.jpg)
- **Fix:** Add one darker token for control borders and use the muted text colour for placeholders.

#### UX-39 Notes tabs are cut off and incomplete

- **Where:** Draft Studio, notes · All · both · 1280 · journey J2
- **What happens:** The last tab label runs out of its box ("Imagens", "Briefing" in Portuguese). The tabs have no panels for screen readers, and arrow keys do not move between them.
- **Why it matters:** WCAG 4.1.2 Name, Role, Value; 1.3.1.
- **Evidence:** [draft-scrolled-1280-pt](screens/draft-scrolled-1280-pt.jpg) · [import-done-1280-pt](screens/import-done-1280-pt.jpg)
- **Fix:** Let the tabs wrap or shorten the labels. Add the full tab pattern.

#### UX-40 A first-run card with nothing to do

- **Where:** Home, no editorial pipeline · Admin · pt-BR · 1280 · journey J1
- **What happens:** A workspace with only the compliance feature shows "Comece sua primeira execução". The card has no step and no button. Runs and Ideas are not in the menu.
- **Why it matters:** H2 real-world, H10 help.
- **Evidence:** [home-solo-1280-pt](screens/home-solo-1280-pt.jpg)
- **Fix:** Offer the actions this workspace has: import a draft, or turn on a feature.

#### UX-41 Import says nothing about its result

- **Where:** Drafts, import · Editor · both · 1280 · journey J3
- **What happens:** A draft of two words imports with no comment (text only; the image shows a longer draft). After the import no message appears and the button never shows progress. The new draft opens as "Needs changes".
- **Why it matters:** H1 visibility.
- **Evidence:** [import-done-1280-pt](screens/import-done-1280-pt.jpg)
- **Fix:** Say "Imported. It needs changes before review." and warn about very short text.

#### UX-42 Webhook deliveries have no headers or details

- **Where:** Webhooks · Admin · pt-BR · 1280 · journey J1
- **What happens:** The table has no header row, no time and no error code. "Desistiu" does not say why.
- **Why it matters:** WCAG 1.3.1, H9 errors.
- **Evidence:** [settings-webhooks-1280-pt](screens/settings-webhooks-1280-pt.jpg)
- **Fix:** Add headers, time and the last answer code.

#### UX-44 An accepted invite still looks open

- **Where:** Features and team · Admin · en-US · 1280 · journey J1
- **What happens:** A person who joined shows as a member and also in the invite list with **Revoke**. The link itself no longer works. From code, not seen: the list has no status filter, so revoked and expired invites also stay with **Revoke**.
- **Why it matters:** H1 visibility.
- **Evidence:** Text: "join.new@example.com · Editor / Revoke" beside the same member.
- **Fix:** List only open invites: not accepted, not revoked, not expired.

#### UX-47 No waiting count per workspace

- **Where:** Workspace strip · Admin · pt-BR · 1280, 375 · journey J5
- **What happens:** With three or nine workspaces, the strip shows names and colours only. The person must open each one to see what waits. Switching and scrolling the strip work well. J5 asks that a person does not open a workspace only to find it empty.
- **Why it matters:** H6 recognition.
- **Evidence:** [home-1280-pt](screens/home-1280-pt.jpg)
- **Fix:** Show the count of waiting items on each tab.

### Severity 1: cosmetic

#### UX-45 Small targets

- **Where:** Ideas, Settings · All · both · 1280, 375 · journey J2
- **What happens:** Idea checkboxes (15 px), source links and the two fold-out lines (18 px high), and **Edit** in Settings are below 24 px. The check and skip buttons are 28 px.
- **Why it matters:** WCAG 2.5.8 (version 2.2, outside the 2.1 goal).
- **Evidence:** [settings-source-edit-1280-en](screens/settings-source-edit-1280-en.jpg)
- **Fix:** Give checkboxes and text links a 32 px hit area, 44 px on phones.

#### UX-46 Plurals, money and names

- **Where:** Home, Settings · All · both · 1280 · journey All
- **What happens:** "1 drafts", "1 endpoints de notificação", "1 recursos ativos". Portuguese shows "$41.70 de $50.00" on Home and "US$ 2,13" on Runs. The budget label wraps. The third first-run step is named "0 de 0 verificados".
- **Why it matters:** H4 consistency.
- **Evidence:** [home-1280-pt](screens/home-1280-pt.jpg) · [settings-webhooks-1280-pt](screens/settings-webhooks-1280-pt.jpg) · [home-run-no-campaign-1280-pt](screens/home-run-no-campaign-1280-pt.jpg)
- **Fix:** Use plural rules and one money format. Name the step "Conectar apps".

#### UX-48 An old SEO result stays beside a new error

- **Where:** SEO · Editor · en-US · 1280 · journey J2
- **What happens:** After a failed second check, "Request failed (500)" appears above the old grade. The answers were simulated.
- **Why it matters:** H1 visibility.
- **Evidence:** Text: "Request failed (500)" with grade "C" still on the page.
- **Fix:** Clear or mark the old result.

## Screens by state

"Yes" means reviewed in the browser. "Fails" means the state exists and a finding covers it. "—" means the state does not apply. "Not reviewed" without a reason means not tried.

| Screen | Empty | Loading | Error | Long content | Disabled with a reason | Unsaved changes |
|---|---|---|---|---|---|---|
| Sign-in | — | Fails (UX-34) | Fails (UX-33) | — | — | — |
| Join | — | Not reviewed: not simulated | Fails (UX-35) | Not reviewed: one short form | — | — |
| First-run wizard | Yes | Not reviewed: not simulated | Not reached: the server accepted the test answers | — | None seen | Not reviewed: one pass per empty database |
| Home | Yes | Yes | Page load: yes. Run error: fails (UX-04) | Yes | Fails (UX-08) | — |
| Content Ideas | Yes | Fails (UX-06) | Yes, with the empty text below | Yes | Fails (UX-22) | Not reviewed: note field only |
| Drafts | Yes | Fails (UX-06) | Yes, with the empty text below | Not reached: the list shows few statuses (UX-02) | From code, not seen | — |
| Import draft | Yes | Fails (UX-41) | Not reached: short text was accepted | Yes | From code, not seen | Not reviewed |
| Draft Studio | — | Fails (UX-36) | Fails (UX-36) | Yes | Fails (UX-22, UX-09) | Fails (UX-03, UX-49) |
| Draft Studio: publish failed | — | — | Fails (UX-50), from code, not seen | — | — | — |
| Draft Studio: Brief | Not reached: each demo draft had a brief | Not reached: no brief action ran | Not reviewed | Yes | Yes (**Revise** says "Write the notes first.") | Not reviewed |
| Draft Studio: Images | — (the tab hides without images) | Not reviewed | Not reviewed | Yes | Yes ("As imagens não podem ser alteradas neste status.") | Not reviewed |
| Draft Studio: AI proposals | — (the block hides without proposals) | Not reviewed | Not reviewed | Fails (UX-07) | Not reviewed | — |
| Send to AI | Yes | Not reached: only a test AI app was connected | Fails (UX-19) | Yes | Yes ("Not set up") | Fails (UX-19) |
| Runs | Yes | Fails (UX-06) | Fails (UX-06) | Yes | None seen | — |
| SEO | Yes | Not reviewed: not simulated | Private address: yes. Second check: fails (UX-48) | Results reviewed with a simulated answer | None seen | — |
| Connect AI | Yes | Not reviewed: not simulated | Not reviewed | Yes | — | — |
| Campaign | Yes | Yes (may change with #290) | Load: yes (may change with #290). Save: fails (UX-16) | — | Yes | Yes |
| Brand | Yes | Fails (may be fixed by #289) | Load: fails (may be fixed by #289). Save: fails (UX-16) | Yes | None seen | Fails (UX-17) |
| Trusted Sources | Yes | Fails (UX-06) | Fails (UX-06) | Yes (10 rows) | None seen | From code, not seen |
| Published posts | Yes | Fails (UX-06) | Fails (UX-06) | Yes (25 rows) | None seen | Not reviewed |
| Connected Apps | Yes | Fails (UX-06) | Fails (UX-06) | Yes (6 rows) | None seen | From code, not seen |
| Webhooks | Yes | Fails (UX-06) | Fails (UX-06) | Yes (5 deliveries) | None seen | Not reviewed |
| Features and team | Yes | Fails (UX-06) | Fails (UX-06) | Yes | None seen | — |
| Workspace colour | Yes | Not reviewed | Not reviewed | — | None seen | Not reviewed |

**Dialogs and smaller parts**

| Part | Result |
|---|---|
| Draft Studio: publish confirmation with mode choice | Reviewed: text, `axe` and one publish. No finding on the dialog itself. |
| Draft Studio: Decline | Reviewed. Escape loses the focus (UX-12) |
| Draft Studio: "Approve without AI review?" | Reviewed: the text is clear and names the publish step |
| Draft Studio: phone notes drawer | Reviewed: Escape closes it and returns the focus |
| Runs: run options | Opened and read; a run with changed options was not started |
| SEO: page check and site check | Page check reviewed with a simulated answer. Site check not reviewed. |
| Join while signed in as another person | Reviewed: the page asks for the invited person's password. It does not say that another account is signed in. |

**Not reached:** the re-verify cost prompt, the sitemap import, and the Brand YAML import and export. The one-time invite link and the one-time webhook secret were not seen; Macy refused the test address for the webhook. Sign-in with Google (not configured), a live AI run and a real SEO check of a public site were not possible. No first run with real sources was completed.

## Consistency with the design system

- **One primary button per screen:** Kept on most screens. In Draft Studio the primary moves between **Approve**, **Approve & next** and a disabled **Publish**.
- **Reading first:** Broken in Draft Studio (UX-07) and in Sources and Apps (UX-31).
- **No page needs scrolling to know what waits:** Kept on Home at 1280 px for the counts. Hidden statuses break it (UX-02).
- **Shapes:** The guide asks for 6 px inputs. Settings inputs look like pills because the `rounded-lg` class now means 16 px.
- **Colour:** Red means skipped, failed or no source. Low scores use the same red (UX-11).
- **Status chips:** Drafts and ideas use them. Runs and webhook deliveries do not.
- **Voice:** Buttons name actions well. Codes and mixed languages break the rule (UX-27).
- **Motion:** `prefers-reduced-motion` turns transitions off, as the guide says. No transition ran in the browser with that setting.

## Dark theme

Studio has no dark theme, and it does not need one now.

- We assume that people read in an office or on a phone by day. No journey fails because of the light theme.
- [ADR-044](../../adr/ADR-044-open-design-system-design-md.md) records no request for it, and names such a request as a reason to revisit.
- The proof colours carry meaning. A second theme needs a second measured set for each colour and tint, and twice the visual checks.
- Older screens still use fixed colour classes. Move them to the design tokens first; the theme is cheap after that.

Revisit when the team asks for it, or when work in the evening becomes common.

## Proposed grouping of fixes

Each line is a set of small changes, not one change.

1. **Blocking (first), 14 findings:** UX-01, UX-02, UX-49, UX-03, UX-04, UX-05, UX-06, UX-08, UX-09, UX-12, UX-50, UX-15, UX-16, UX-19.
2. **Clarity (next), 21 findings:** UX-07, UX-10, UX-11, UX-13, UX-14, UX-17, UX-18, UX-43, UX-20, UX-21, UX-22, UX-24, UX-25, UX-26, UX-27, UX-28, UX-29, UX-31, UX-32, UX-33, UX-41.
3. **Polish (last), 15 findings:** UX-23, UX-30, UX-34, UX-35, UX-36, UX-37, UX-38, UX-39, UX-40, UX-42, UX-44, UX-47, UX-45, UX-46, UX-48.

Start with UX-02: it needs a change in the drafts list on the server and in two screens. UX-01 needs the owner's decision before any work.

## Appendix: functional bugs

The first row is a gap between the specification and the screen. The other rows are bugs. Two rows are from code, not seen: UX-49 and UX-50.

| Bug | Steps to reproduce | Result | Expected |
|---|---|---|---|
| UX-01 | Connect a publisher. Open a draft that is ready for review. Click **Approve**. | The draft is published. The specification asks for this, but the bar does not say so. | The interface states it first. |
| UX-02 (#306) | Open a draft that is ready. Edit the title and save. Open Drafts. | The draft is not in the list or on Home. | The draft shows with its status. |
| UX-03 (#305) | Open a draft. Click **Edit text**, change the title, open Home, then come back. | The change is gone. | A warning before the page changes. |
| UX-49 (#305) | Open a draft that is ready. Click **Edit text**, change the title, click **Approve** without a save. | Expected from code: the old text is approved and the edit is lost. | **Approve** waits until the edit is saved or discarded. |
| UX-50 (#307) | Connect a publisher that refuses the post. Click **Approve**. | Expected from code: the draft reads "Approved" with no error. | The failure and its reason show. |
| UX-04 (#307) | Open Home in a workspace with no campaign. Click **Run now**. | Nothing visible happens. The server answers 400. | The message shows on Home. |
| UX-06 (#307) | Make the runs request fail. Open Runs. | "No runs yet." | An error with **Try again**. |
| UX-08 (#309) | Sign in as a viewer. Click **Approve** on a Home card. | A permission error. | The button is disabled with a reason. |
| UX-09 (#309) | Sign in as a viewer. Open a draft, click **Edit text**, change it, save. | A role error. | **Edit text** is disabled. |
| UX-19 (#310) | Open **Send to AI**. Paste `{bad json`. Click **Show changes**. | The text replaces the article in the preview. | An error under the field. |
| UX-05 (#312) | Open a draft with two or more workspaces. Scroll down. | The bar is behind the header. | The bar stays visible. |
| UX-44 (#311) | Accept an invite. Open Features and team as the admin. | The invite shows with **Revoke**. | Only open invites show. |
| UX-43 (#308) | Approve a draft while the publisher saves in draft mode. | The bar reads "Published" with a date. | The status says that the post is a draft at the destination. |
