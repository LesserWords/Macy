# Design

## Brief (`ui-quality`)

1. **Who:** a workspace admin who opens Settings on a bad network or a failing API.
2. **Main task:** know whether a value is empty or did not load.
3. **Must make easy, in order:** see that loading failed and what failed; try again; continue in the form.
4. **Must not change:** the loaded forms, routes, roles, the top banner, workspace isolation.
5. **Design source:** `web/DESIGN.md`. The alert uses the same classes as the top banner.

## States (Campaign, Sources, Brand, Connected Apps)

| State | Panel shows | Screen reader |
|---|---|---|
| Loading | `Opening {{name}}…` | `status`: reads the line |
| Failed | Message and **Try again** | `alert`: reads the message; the button is described by it |
| Retrying | `Opening {{name}}…` and **Try again** with `aria-disabled` | `alert`: reads the new line; focus stays on the button |
| Loaded | The form, or the empty form for a workspace with no value | After a retry, focus moves to the panel heading |

The tile summary is blank until the value loads. It never says "No brand voice yet" or "0 of 0 verified" for a value that did not load.

## Texts

| Key | `en-US` | `pt-BR` |
|---|---|---|
| `settings.campaign.loadFailed` | The campaign of {{name}} did not load. | A campanha de {{name}} não carregou. |
| `settings.brand.loadFailed` | The brand voice of {{name}} did not load. | A voz da marca de {{name}} não carregou. |
| `settings.sources.loadFailed` | The trusted sources of {{name}} did not load. | As fontes confiáveis de {{name}} não carregaram. |
| `apps.loadFailed` | The connected apps of {{name}} did not load. | Os apps conectados de {{name}} não carregaram. |
| `settings.savedNotReloaded` | Your change was saved, but {{name}} did not reload. | Sua alteração foi salva, mas {{name}} não recarregou. |

The retry button and the loading line reuse `nav.retry` and `nav.opening`.

## Focus order

1. Panel tile, then the alert button, then the next control of the page.
2. A retry that fails leaves focus on the button.
3. A retry that works moves focus to the heading of the loaded form. It does not move focus if the admin moved to another control.
4. When the loaded form is replaced by the alert while focus was inside it, focus moves to **Try again**.

## Loading

- `loadSetup` runs the five requests at the same time. One failure does not hide the other four.
- A response for a workspace that is no longer open is still dropped.
- A failed capabilities request marks the four panels as failed. Without it, a panel would show the loading line with no retry.
- A later reload that fails keeps the values already loaded, except after a write of that value: then the panel shows the failure.
- A failed setup load does not stop the webhooks, members and invites loads. The error is rethrown after them.
- Stale reads: each successful write counts per value. A read that started before a newer write of its value is dropped, and it changes no value, flag or failure.
- Refused write: a write that fails changes no panel. Only the values a successful write changed are forgotten when their reload fails.
- Page message: a write that worked but whose reload failed shows `settings.savedNotReloaded` in the page alert, not the error text. A retry that works clears it.
