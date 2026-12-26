# F16 — Publishing

**Status:** Done · **Milestone:** M4 · **Plan items:** M4-05 · **ADRs:** 008, 021 · **OpenSpec capability:** `publishing`

## User story
As an owner, approved articles are published through the destination I configured (a Markdown export, or my n8n flow into any CMS), and the published URL is recorded.

## Scope
- In:
  - `Publisher` port and contract suite;
  - `markdown_export` and `http_webhook` plugins;
  - `publications` table;
  - `article.published` event;
  - a sample n8n flow doc.
- Out: native CMS plugins (Phase 3).

## Acceptance criteria
- **AC1** WHEN a draft is approved, THEN a `PublishRequest` is sent to the configured publisher, and `PublishedContent` is stored in `publications`.
- **AC2** WHEN publishing is retried for the same (draft, destination), THEN no duplicate is created (unique key).
- **AC3** WHEN `mode=draft`, THEN the destination never makes the content public. This is checked by the contract suite, and staging forces `draft`.
- **AC4** WHEN `http_webhook` publishes, THEN the request is signed (Standard Webhooks). The response must validate as `PublishedContent`; otherwise the status is `failed`, with the error stored and retry possible.
- **AC5** WHEN publishing succeeds, THEN `article.published` is emitted with the URL, without its user part. The stored publication holds the same URL. When the URL can hide a credential, the event shows `hidden address` and the publication holds no URL. A republish whose answer has no URL keeps the stored one. A failed retry keeps the stored URL.
- **AC6** WHEN `markdown_export` runs, THEN a file with front-matter (title, meta, slug, locale) and the body is written. The article URL does not take over a user part or query of `base_url`, and keeps its fragment (`https://site.example.com/#/blog`). A `base_url` that cannot be read, or can hide a credential, fails the publication before a file is written.
- **AC7 (`M18-06` S16, #145)** WHEN an approver publishes from Studio, THEN the confirm dialog offers **Publisher default** (preselected), **Draft (not public)** or **Live (public)**, and `POST /api/v1/drafts/{id}/publish` passes `mode` (`draft` or `live`, left unset for the default) to `publish_draft` (the destination is always the configured publisher; the route refuses any other field). Staging still forces `draft`. WHEN a published article changes mode (draft to live or back), THEN a `publication.mode_changed` event records the old mode, the new mode, the requested mode, the answered status and the actor.
- **AC8 (#354)** WHEN a publisher answers `draft`, or answers `scheduled` to a live request, THEN the publication is stored with `status = published` and `mode = draft`, and Studio shows it as sent as draft, never as live. `article.published` keeps the requested mode and the answered status. A `scheduled` answer keeps its date in `scheduled_at` until the post is live. WHEN a published article is published as live again and the answer is not live, THEN `publication.mode_changed` is emitted, also when the stored mode stays `draft`.
- **AC9 (#366)** WHEN a publish asks for a draft and the publisher answers `scheduled`, THEN the publish fails, no `article.published` is emitted, and a live publication keeps its status, mode, address and dates. The reason names the post and the repair. Studio shows it after **Approve** and after **Publish**, and `macy publish` prints it and ends with exit code 1.

## Data
`publications`

## Interfaces
- `Publisher.publish(PublishRequest) -> PublishedContent`

## Tests
| Seam | Test | E2E |
|---|---|---|
| plugins | Contract suite (idempotent, draft never live, url recorded) for both plugins + fake | — |
| integration | `http_webhook` against the test receiver (signature, bad response → failed) | — |
| UI | Approve → `publications` row; file or webhook received | **J6** |

## Dependencies
F15, F05, F06
