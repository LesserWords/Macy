# Design

## Goals

- One pattern: loading, failed with **Try again**, loaded. Reuse `LoadGate`.
- Keep every value in its workspace: each load still goes through `fetchFor`.

## Decisions

| Topic | Decision |
|---|---|
| Panels and list screens | `LoadGate` for Published Posts, Webhooks, Features and team, Runs, Drafts and Ideas |
| Home | Each lane says its own list did not load. The page banner keeps **Try again**. A loaded list stays usable. |
| Home checklist | A value that did not load has no "Done" or "Not done" state |
| Write order | One write counter per value. An older read or failed reload is dropped. |
| Open invites | Filter in SQL: not accepted, not revoked, not expired. No history view. |
| Connected Apps | Reset the form when the saved plugin or settings of the chosen app change |

## Do Not Touch

- `openDraft` and the Draft Studio decision bar.
