# Design

## Unsaved changes (#305)

`DraftStudio` reports "unsaved" to `App`. `App` asks with `window.confirm` before a tab change, a workspace switch, **Back** and browser history. `beforeunload` covers a closed tab.

One rule for all actions: while text is unsaved, an action that changes the status or replaces the text is **disabled** with the reason. It does not ask. Only leaving asks. The actions are **Approve**, **Approve & next**, **Publish**, **Decline**, **Quick check**, **Full check**, accept of an AI proposal, accept in **Send to AI**, save of an image slot, and **Run** and **Write** in the Brief tab. **Save**, **Discard changes**, preview, copy, **Verify facts** and discard of a proposal stay active.

| State | Screen |
|-------|--------|
| No changes | Decision bar as today |
| Unsaved | Status line in the bar with the reason and **Discard changes**; blocked actions disabled |
| Leave while unsaved | Confirmation; **Cancel** keeps the draft and the text |

| Key | en-US | pt-BR |
|-----|-------|-------|
| `studio.unsaved` | Save or discard your changes first. | Salve ou descarte suas alterações primeiro. |
| `studio.discard` | Discard changes | Descartar alterações |
| `studio.leaveUnsaved` | This draft has unsaved changes. Leave and lose them? | Este rascunho tem alterações não salvas. Sair e perdê-las? |

Focus order: the reason and **Discard changes** come before the decision buttons. A disabled button is not in the tab order. Screen reader: the reason is a `status` region, so it is read when the first change is made. Each disabled button points to it with `aria-describedby`. After **Discard changes**, focus moves to **Edit text**.

While such a request runs, the three text fields are read-only and a `status` line says **Working… wait before you edit.** **Save changes** and **Discard changes** sit in the sticky bar while the person edits or has unsaved text, so the bar keeps its height. A discarded proposal reloads only the proposals.

## Draft list (#306)

`GET /api/v1/drafts` returns one row for each idea: the highest brief version, then the highest revision. All statuses are included. The default has no limit. `reject` shows in the **Writing** lane; only `declined` leaves the board. MCP and the weekly report keep their query.

The Drafts list puts drafts that need action first and shows 50, then **Show more**. The review count on Home counts only the latest draft of each idea.

## Sent as draft (#308)

The list and the detail give the publication mode and destination. A published draft with no live publication shows as `sent_draft`: chip **Sent as draft**, lane **Ready**.

| Key | en-US | pt-BR |
|-----|-------|-------|
| `studio.status.sent_draft` | Sent as draft | Enviado como rascunho |
| `studio.sentAsDraftOn` | Sent as draft to {{destination}} on {{date}} | Enviado como rascunho para {{destination}} em {{date}} |
| `studio.publishedOn` | Published (live) on {{date}} | Publicado (no ar) em {{date}} |

The **Published posts** list shows the same chip on a row sent in draft mode. This needs `mode` in the items of `GET /api/v1/publications`; `null` reads as live, because an imported post is already on the site. The rows returned do not change (F08 AC3). The Home step "published posts" keeps its count of all rows: a count of live posts needs a new aggregate and is not part of this change. The summary on the Settings card "published posts" is the same count and stays too.

## Pasted answer (#310)

An answer is broken when it starts with `{` or a JSON code fence, or names `"body_md"`, and it does not parse into the expected shape. JSON of another shape is refused too, as is a line that opens an object outside a code fence. Plain Markdown stays valid. The error is below the field (`role="alert"`, linked with `aria-describedby`). Focus stays on **Show changes**.

| Key | en-US | pt-BR |
|-----|-------|-------|
| `ai.pasteBroken` | This answer is not valid JSON with body_md. Paste the whole answer again, or only the Markdown text. | Esta resposta não é um JSON válido com body_md. Cole a resposta inteira novamente ou apenas o texto em Markdown. |
| `ai.pasteBrokenSlot` | This answer is not valid JSON with prompt. Paste it again, or only the new prompt. | Esta resposta não é um JSON válido com prompt. Cole novamente ou apenas o novo prompt. |

## Review findings
- Only the newest open applies; no open replaces unsaved text.
- While a request runs, the same actions wait as with unsaved text; the reason is the working line.
- A failed publish after a successful one stores only its error.
- Approved, published and declined drafts cannot be edited.
- `AppShell` publishes the header height (`--header-h`); the sticky bar sits below it (#312).
