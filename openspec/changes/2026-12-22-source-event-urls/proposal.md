# Proposal

**Plan Item:** none — hardening
**Features:** `F04`, `F06`, `F18`, `F20`
**ADRs:** `ADR-008`, `ADR-023`, `ADR-043`

## Why

A source URL can hold a credential. Events, run errors, logs and error reports are not a place for it.

## What Changes

- Source audit events hold only scheme, host and port of `url` and `feed_url`.
- `url_changed` and `feed_url_changed` in each source event say whether the stored value changed.
- A failed feed fetch names the host, not the URL, in its error text.
- A skipped feed is logged with the source domain, not the feed URL.
- `safe_http` refuses a malformed host or port with an error that does not repeat the URL.
- A URL with an `@` after its host can hide a credential before it. Events show `hidden address` for it.
- Error reports to Sentry hold no local variables, no request bodies and no trail of outgoing requests.

## Out of Scope

- Rows written before this change.
- Validation messages that go back to the admin who typed the URL.

## Capabilities

### Modified Capabilities
- `sources`: source events and feed errors hold no URL credential.
- `operations`: error reports hold less captured data.
