## ADDED Requirements

### Requirement: Capability-aware Marketing Studio Shell, Home, and Content Ideas SPA
`web/` SHALL provide a bilingual (`pt-BR`/`en-US`) React + TypeScript SPA with capability- and role-filtered navigation, a **Home** hub (action cards and monthly budget bar), and a **Content Ideas** queue (traffic-light relevance badges, 1-click **Approve** / **Skip**, bulk-skip, and collapsed advanced details), compiled into static `web/dist` assets served by `engine/api` (`ADR-036`).

#### Scenario: Navigation adapts to capabilities/role and Home/Ideas render plain-language controls
- **WHEN** `seo-audit` or `editorial-pipeline` is disabled or the signed-in role is `editor` or `viewer`
- **THEN** disabled capability tabs and **Workspace Settings** are omitted, `pt-BR.json` and `en-US.json` share identical keys, **Home** displays budget & action cards, and **Content Ideas** supports 1-click **Approve**, **Skip**, and bulk-skip
