## ADDED Requirements

### Requirement: Modular FastAPI services API with session/CSRF security and plain-language errors
`engine/api/` SHALL expose tenant-scoped REST endpoints (`/api/v1/capabilities`, `/api/v1/home`, `/api/v1/ideas`, `/api/v1/drafts`, `/api/v1/audits/url`, `/api/v1/mcp/tokens`) authenticated via `HttpOnly` signed session cookies, enforcing CSRF tokens on mutating requests and mapping domain errors into plain-language `{code, user_message, recovery_hint}` JSON (`ADR-036`).

#### Scenario: Login, CSRF enforcement, plain-language error mapping, and tenant isolation
- **WHEN** a member authenticates via `/api/v1/auth/login`, submits a mutating request with or without `X-CSRF-Token`, triggers `PermissionError` or `CapReachedError`, or requests another workspace's data
- **THEN** missing/mismatched CSRF tokens return `403`, domain errors return structured `{code, user_message, recovery_hint}` JSON, and cross-workspace requests fail closed with `403`
