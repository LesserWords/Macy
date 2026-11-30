# briefing Delta Specification

## ADDED Requirements

### Requirement: Depth-parameterized evidence collection and open-web enrichment
The system SHALL parameterize secondary evidence collection in brief generation using the active `ResearchDepthProfile` (`shallow`: `1` matching source / `1` hit / `8` stored docs / `0` open-web queries; `standard`: `3` / `2` / `15` / `0`; `deep`: `8` / `4` / `25` / `2` topic-angle `NewsSearchPort` queries plus budget-guarded Haiku fact extraction on newly fetched evidence docs).

#### Scenario: Brief evidence sweep scales monotonically across shallow, standard, and deep profiles
- **WHEN** editorial briefs are generated for comparable topics under `shallow`, `standard`, and `deep` profiles
- **THEN** secondary source fan-out, stored document limits, open-web `NewsSearchPort` queries, and evidence fact-extraction calls match the exact bounds defined by each `ResearchDepthProfile`

#### Scenario: Deep brief enforces run budget and safe prompt truncation caps
- **WHEN** `deep` briefing gathers up to 25 evidence documents and invokes per-document Haiku fact extraction
- **THEN** `budget.check_run_budget` guards each extraction call (preserving gathered evidence if capped mid-sweep) and prompt builder caps excerpts deterministically while always retaining primary-source provenance

### Requirement: Per-theme research depth override at approval and briefing time
The system SHALL accept an optional explicit `research_depth` override on Gate 1 approval and editorial brief generation, executing Phase 2 hydration and evidence collection at the overridden depth for that topic alone without modifying the parent campaign's saved configuration.

#### Scenario: Topic from shallow discovery uses deep research override on approval
- **WHEN** a campaign configured with `research_depth="shallow"` discovers 20 themes and the owner approves 1 theme with `research_depth="deep"`
- **THEN** that approved topic triggers primary-document hydration followed by a `deep` evidence sweep (`8` sources / `4` hits / `25` docs / `2` open-web queries), while `campaigns.config.research_depth` remains `"shallow"`
