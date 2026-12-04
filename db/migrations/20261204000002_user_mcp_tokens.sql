-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

CREATE TABLE IF NOT EXISTS user_mcp_tokens (
  workspace_id  uuid NOT NULL REFERENCES workspaces(id),
  id            uuid NOT NULL DEFAULT uuidv7(),
  user_id       uuid NOT NULL REFERENCES users(id),
  name          text NOT NULL,
  token_prefix  text NOT NULL,
  token_hash    text NOT NULL UNIQUE,
  last_used_at  timestamptz,
  expires_at    timestamptz,
  revoked_at    timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id),
  UNIQUE (workspace_id, id)
);

-- squawk-ignore require-concurrent-index-creation
CREATE INDEX IF NOT EXISTS user_mcp_tokens_ws_user_idx
  ON user_mcp_tokens (workspace_id, user_id, created_at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON user_mcp_tokens TO app;
GRANT SELECT ON user_mcp_tokens TO readonly;

-- migrate:down
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS user_mcp_tokens CASCADE;
