# UX Review 2026-12: Critical Journeys

This file states what people must be able to do in Macy Studio. It was written before any screen was judged. [REPORT.md](REPORT.md) checks the screens against it.

> **Reference:** Issue #279 · [ADR-036](../../adr/ADR-036-marketing-studio-react-fastapi.md) (Studio) · [ADR-037](../../adr/ADR-037-team-rbac-and-magic-invites.md) (roles) · [ADR-044](../../adr/ADR-044-open-design-system-design-md.md) (reading-first) · [F19](../../features/F19-admin-ui-i18n.md) · [User Guide](../../guides/user-guide.md) · [`web/DESIGN.md`](../../../web/DESIGN.md) · [Report](REPORT.md)

## Quick Summary

- **Who:** A marketing team of non-developers. They read, compare and decide. They seldom type.
- **Where:** A wide screen at the desk, and a phone between meetings.
- **Rule for the review:** A finding matters when it slows, misleads or stops a person in one of these journeys.

```mermaid
flowchart LR
    J1["J1 First start"] --> J2["J2 Weekly routine"]
    J2 --> P["Published post"]
    J3["J3 Import a draft"] --> J2
    J4["J4 Connect an AI client"] -.-> J2
    J5["J5 Three workspaces"] -.-> J2
    J6["J6 Editor and viewer"] -.-> J2
```

| Id | Journey | Role | How often | Main device |
|---|---|---|---|---|
| J1 | First start to first published post | Admin | Once per workspace | Wide |
| J2 | Weekly routine | Admin or editor | Every week | Wide and phone |
| J3 | Import a draft | Editor | Some weeks | Wide |
| J4 | Connect an AI client | Any role | Once per person | Wide |
| J5 | Three workspaces in one sitting | Admin or editor | Every week | Wide and phone |
| J6 | Editor and viewer do their part | Editor, viewer | Every week | Wide and phone |

---

## J1: First Start to First Published Post

- **Who:** The person who installs or receives Macy. They become the admin. They know the brand, not the software.
- **Goal:** One post is live, and the person knows what the next week looks like.

1. Open the Macy address and create the account and the workspace.
2. Pick features and a quick setup.
3. See on Home what is still missing before a run makes sense.
4. Add trusted sources, set the brand voice, and connect the AI and publishing apps.
5. Set the campaign: days, volume, language and spend limits.
6. Start the first run and see that it works.
7. Approve one idea, read the draft, approve it, and publish it.

**Success looks like:**

- The person always knows the next step without the user guide.
- Every setting says what it changes and what it costs.
- A failed or blocked run says why, and what to do.
- The published post has a link on screen.

## J2: Weekly Routine (Run, Gate 1, Gate 2, Publish)

- **Who:** An admin or editor with little time.
- **Goal:** Pick this week's topics and release this week's posts.

1. Open Home and see what waits.
2. Check that the run finished, or start one.
3. **Gate 1:** Compare the new ideas, approve the best, skip the rest.
4. **Gate 2:** Read each draft, check the facts and the findings, fix or ask AI to fix.
5. Approve or decline.
6. Publish, and see the result.

**Success looks like:**

- The best ideas stand out from thirty, and the person can explain why they are best.
- The person can sort, group or filter when the list is long.
- The draft is on screen as soon as it opens. Controls do not push it away.
- Each decision gives feedback, and a wrong click is easy to correct.
- Nothing is lost when the person leaves a form.

## J3: Import a Draft

- **Who:** An editor who has a text from a writer or from a chat.
- **Goal:** The text gets the same checks and gate as a Macy draft.

1. Find the import from the drafts screen.
2. Paste the text and pick the format.
3. Understand what happens next and what it costs.
4. Land in the draft, read the result, and continue with Gate 2.

**Success looks like:**

- The person knows which format to pick.
- A refused import says what to change, and keeps the text.
- The imported draft opens for reading at once.

## J4: Connect an AI Client

- **Who:** Any member who uses a chat or an editor with AI.
- **Goal:** The AI tool can read this workspace.

1. Open Connect AI from any screen.
2. Pick the tool.
3. Copy the address, or create a token.
4. Paste it into the tool and try a starter prompt.
5. Later, end a token that is no longer used.

**Success looks like:**

- A non-developer knows which of the options is theirs.
- The token is copied before it disappears.
- The screen says that the connection works, or how to check it.

## J5: Three Workspaces in One Sitting

- **Who:** A person who runs three brands.
- **Goal:** Clear what waits in each brand, and never act in the wrong one.

1. See which workspace is open.
2. See which workspaces have work waiting.
3. Switch, decide, and switch again.
4. Find unsaved work again after a switch.
5. Do the same on a phone.

**Success looks like:**

- The open brand is clear on every screen, also at the moment of approval.
- The person does not open a workspace only to find that it is empty.
- No text, decision or setting lands in the wrong workspace.

## J6: Editor and Viewer Do Their Part

- **Who:** An editor (decides and publishes) and a viewer (reads, for example a client or a manager).
- **Goal:** Each sees what they may do, and why the rest is off.

1. Open the invite link, choose a password, and join.
2. Read the interface in their own language.
3. **Editor:** Do J2 without an admin.
4. **Viewer:** Read ideas, drafts and facts.
5. Learn whom to ask when something is off.

**Success looks like:**

- No control fails after the click because of the role.
- A disabled control says its reason on a phone and to a screen reader, not only on hover.
- The viewer never thinks that work waits for them.
