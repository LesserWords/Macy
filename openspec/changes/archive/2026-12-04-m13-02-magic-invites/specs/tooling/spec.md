# tooling Delta Specification

## ADDED Requirements

### Requirement: CLI workspace invite management subcommands
The `macy` CLI SHALL provide `macy invite create`, `macy invite list`, and `macy invite revoke` subcommands delegating to `engine.services` (`ADR-037`).

#### Scenario: CLI creates, lists, and revokes workspace invites
- **WHEN** an operator runs `macy invite create --workspace <slug> --email <email> --role editor`, `macy invite list --workspace <slug>`, and `macy invite revoke <id> --workspace <slug>`
- **THEN** the invite is created (returning the one-time token), listed without raw token secrets, and marked revoked with exit code `0`
