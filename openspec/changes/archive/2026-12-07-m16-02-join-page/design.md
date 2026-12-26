# Design — `M16-02` Join Page

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-02) · [F01](../../../../docs/features/F01-access-and-workspaces.md) · [H1 Plan](../../../../docs/plans/H1.md)

```mermaid
flowchart TD
    Link["?invite=token"] --> Info["POST /api/v1/auth/invite"]
    Info --> Page["Join page"]
    Page -- "signed in as invitee" --> Accept["POST /api/v1/auth/invite/accept"]
    Page -- "password" --> Accept
    Page -- "Continue with Google" --> G["/api/v1/auth/google/start?invite="] --> CB["callback: accept with verified email"]
    Accept & CB --> Svc["services.accept_workspace_invite (H1-01)"] --> Session["session for the invitee"]
```

- The service keeps every `H1-01` rule: an existing account proves identity (session or password) and keeps its credentials; the token grants membership only.
- The route refuses a signed-out accept without a password before the service runs, so no membership is made without a sign-in.
- The token travels in POST bodies, not in API paths, so server logs do not record it.
