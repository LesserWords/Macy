# Design — `M16-02` Onboarding Wizard

> **Reference:** [M16 Plan](../../../../docs/plans/M16.md#m16-02) · [F22](../../../../docs/features/F22-pocket-and-modular-capabilities.md)

```mermaid
flowchart LR
    Boot["Studio opens"] --> Need["GET /api/v1/auth/setup"]
    Need -- "needed" --> S1["1 Account"] --> S2["2 Features & apps"] --> S3["3 Website"]
    S3 --> Post["POST /api/v1/auth/setup"] --> Svc["bootstrap_onboarding\n(advisory lock, zero-workspace check)"]
    Svc --> Seed["autoseed_from_url (optional)"] --> Session["session for the new admin"]
    Need -- "not needed" --> SignIn["Sign in"]
```

- The setup routes are public only while the database has zero workspaces; the service checks this inside the locked transaction.
- The workspace slug comes from the workspace name (lowercase, dashes).
- A preset override sends the Ollama address as `llm.settings.base_url` or the API key as `llm.secrets.api_key`, as the Streamlit wizard does.
