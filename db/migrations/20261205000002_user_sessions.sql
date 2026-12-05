-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- H1-06 / ADR-040: revocable server-side Studio sessions (opaque cookie, hash stored).
CREATE TABLE IF NOT EXISTS user_sessions (
  id          uuid NOT NULL DEFAULT uuidv7(),
  user_id     uuid NOT NULL REFERENCES users(id),
  token_hash  text NOT NULL UNIQUE,
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  revoked_at  timestamptz,
  PRIMARY KEY (id)
);

-- squawk-ignore require-concurrent-index-creation
CREATE INDEX IF NOT EXISTS user_sessions_user_idx ON user_sessions (user_id);

GRANT SELECT, INSERT, UPDATE, DELETE ON user_sessions TO app;

-- migrate:down
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS user_sessions;
