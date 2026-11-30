# approvals Delta Specification

## ADDED Requirements

### Requirement: Scalable Gate 1 theme-decision shortlist UX for 5 to 30 candidates
The Admin UI Gate 1 Opportunity Report SHALL display up to `30` candidate themes with clear pool-progress feedback (`Found X / Target N`), auto-widening or partial-cap status indicators, client-side filtering (`All`, `Recommended`, `Already Covered`, `Approved`, `Rejected`), a `Hide already covered` toggle, compact expandable theme rows, a per-theme `research_depth` override selector beside **Approve & Brief**, and a **Bulk Reject** action in both `pt-BR` and `en-US`.

#### Scenario: Gate 1 displays progress status, filters, depth override, and bulk reject for large theme pools
- **WHEN** an owner opens Gate 1 for a run targeting `25` candidate themes in `pt-BR` or `en-US`
- **THEN** the UI shows `Found X / Target 25`, allows filtering out `Already Covered` items, lets the owner override `research_depth` (`shallow | standard | deep`) when approving a chosen theme, and lets the owner reject unselected scored themes in bulk

#### Scenario: Bulk reject marks only eligible remaining themes under creator authorization
- **WHEN** an authorized campaign creator triggers **Bulk Reject** on remaining undecided topics (or selected items)
- **THEN** matching pending opportunities transition atomically to `rejected` via `services`, preventing unauthorized users from performing bulk mutations
