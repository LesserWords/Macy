# Proposal

**Plan Item:** none — hardening
**Features:** `F04`, `F05`, `F06`, `F08`, `F16`, `F18`, `F20`
**ADRs:** `ADR-008`, `ADR-023`, `ADR-043`

## Why

A source URL or an app address can hold a credential. Events, run errors, logs and error reports are not a place for it.

## What Changes

- Source audit events hold only scheme, host and port of `url` and `feed_url`.
- `url_changed` and `feed_url_changed` in each source event say whether the stored value changed.
- A failed feed fetch names the host, not the URL, in its error text.
- A skipped feed is logged with the source domain, not the feed URL. The run error names the source domain too.
- `safe_http` refuses a malformed host or port with an error that does not repeat the URL.
- A URL with an `@` after its host can hide a credential before it. Events show `hidden address` for it.
- App events show addresses as scheme, host and port, and mask sensitive values. `settings_changed` lists the settings that changed.
- Source validation, AI app address, sitemap and onboarding errors and logs name at most the scheme, host and port.
- A host with a character that no host name has, such as `;` or `&`, is refused, and events show `hidden address` for it.
- A same-host redirect works for an IPv6 address.
- A refused URL is not repeated when it has no scheme, or a tab or line end.
- Error reports to Sentry hold no local variables, no request bodies, no command line and no trail of outgoing requests. A tag names the CLI command.
- No process logs the address of an outgoing request of its HTTP clients.
- The address of an exported article does not take over the user part or query of the app address. The `article.published` event holds no user part.
- A stored publication holds no user part either. Both keep the fragment, because some sites use it as the page address.
- An export app whose address cannot be read, or can hide a credential, fails the publication with a text that names the repair.
- A run with a saved AI app address that is refused fails with a text that names the repair. It does not stay `running`. The same is true for research and scoring from a chat. A draft check or import is refused before anything changes.
- A monitor event holds no user part, no query and no fragment.
- Research, evidence and crawl logs name at most the scheme, host and port of a page. A refused article or crawl address is not repeated. A failed write of a page names the workspace only. One link or redirect that does not parse does not end a crawl or an audit.

## Capabilities

### Modified Capabilities
- `sources`: source events and feed errors hold no URL credential.
- `integrations`: app events hold no credential, and a refused AI app address stops a run cleanly.
- `operations`: error reports, fetch errors, logs and monitor events hold less captured data.
- `publishing`: the address of a published article holds no credential of the app.
