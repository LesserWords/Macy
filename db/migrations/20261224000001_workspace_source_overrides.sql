-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- F04 / ADR-022: a workspace switches a shared pack source on or off for itself only.
-- `source_id` has a plain FK: a shared source has no workspace, so a composite FK cannot match.
CREATE TABLE IF NOT EXISTS workspace_source_overrides (
  workspace_id uuid NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
  source_id    uuid NOT NULL REFERENCES sources (id) ON DELETE CASCADE,
  enabled      boolean NOT NULL,
  updated_by   uuid NOT NULL REFERENCES users (id),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (workspace_id, source_id)
);

-- No DELETE for `app`: Macy only sets a choice. The runbook removes one as `owner`.
GRANT SELECT, INSERT, UPDATE ON workspace_source_overrides TO app;
REVOKE DELETE ON workspace_source_overrides FROM app;
GRANT SELECT ON workspace_source_overrides TO readonly;

-- migrate:down
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS workspace_source_overrides;
