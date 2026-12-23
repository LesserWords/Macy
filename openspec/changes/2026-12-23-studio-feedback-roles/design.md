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

## Write and read order (internal rules)

Each rule has a test in `web/src/__tests__/StudioFailures.test.tsx`.

| Rule | Test |
|---|---|
| A capabilities answer older than a toggle changes nothing | "does not let an older capabilities read undo a later toggle", "ignores an overtaken capabilities answer whole, panels included" |
| **Edit** on a source waits for the reload | "disables Edit on a source while the sources are being reloaded" |
| An older reload that fails leaves the newer write's form | "keeps the form of a newer write when the reload of an older one fails" |
| "Saved but not reloaded" ends only when every written value is read again | "drops 'saved but not reloaded' …", "keeps 'saved but not reloaded' when an older reload works afterwards" |
| A panel retry keeps another message | "keeps the message of a refused write when a panel is retried" |

## Do Not Touch

- `openDraft` and the Draft Studio decision bar.
