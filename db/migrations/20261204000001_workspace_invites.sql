-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

CREATE TABLE IF NOT EXISTS workspace_invites (
  workspace_id  uuid NOT NULL REFERENCES workspaces(id),
  id            uuid NOT NULL DEFAULT uuidv7(),
  email         text NOT NULL,
  role          text NOT NULL CHECK (role IN ('admin', 'editor', 'viewer')),
  token_hash    text NOT NULL UNIQUE,
  invited_by    uuid NOT NULL REFERENCES users(id),
  expires_at    timestamptz NOT NULL,
  accepted_at   timestamptz,
  revoked_at    timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id),
  UNIQUE (workspace_id, id)
);

-- squawk-ignore require-concurrent-index-creation
CREATE INDEX IF NOT EXISTS workspace_invites_ws_created_idx
  ON workspace_invites (workspace_id, created_at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON workspace_invites TO app;
GRANT SELECT ON workspace_invites TO readonly;

-- migrate:down
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS workspace_invites CASCADE;
