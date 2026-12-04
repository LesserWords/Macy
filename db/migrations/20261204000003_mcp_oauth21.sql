-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

CREATE TABLE IF NOT EXISTS mcp_oauth_clients (
  id                          uuid NOT NULL DEFAULT uuidv7(),
  client_id                   text NOT NULL UNIQUE,
  client_secret_hash          text,
  client_name                 text NOT NULL,
  redirect_uris               jsonb NOT NULL DEFAULT '[]'::jsonb,
  grant_types                 jsonb NOT NULL DEFAULT '["authorization_code", "refresh_token"]'::jsonb,
  response_types              jsonb NOT NULL DEFAULT '["code"]'::jsonb,
  token_endpoint_auth_method  text NOT NULL DEFAULT 'none',
  scope                       text,
  metadata                    jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at                  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS mcp_oauth_grants (
  workspace_id        uuid REFERENCES workspaces(id),
  id                  uuid NOT NULL DEFAULT uuidv7(),
  client_id           text NOT NULL REFERENCES mcp_oauth_clients(client_id),
  user_id             uuid REFERENCES users(id),
  pending_request_id  text UNIQUE,
  redirect_uri        text NOT NULL,
  code_challenge      text NOT NULL,
  state               text,
  scopes              jsonb NOT NULL DEFAULT '[]'::jsonb,
  resource            text,
  auth_code_hash      text UNIQUE,
  code_expires_at     timestamptz,
  code_used_at        timestamptz,
  access_token_hash   text UNIQUE,
  access_expires_at   timestamptz,
  refresh_token_hash  text UNIQUE,
  refresh_expires_at  timestamptz,
  revoked_at          timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id),
  UNIQUE (workspace_id, id)
);

-- squawk-ignore require-concurrent-index-creation
CREATE INDEX IF NOT EXISTS mcp_oauth_grants_ws_user_idx
  ON mcp_oauth_grants (workspace_id, user_id, created_at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON mcp_oauth_clients, mcp_oauth_grants TO app;
GRANT SELECT ON mcp_oauth_clients, mcp_oauth_grants TO readonly;

-- migrate:down
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS mcp_oauth_grants CASCADE;
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS mcp_oauth_clients CASCADE;
