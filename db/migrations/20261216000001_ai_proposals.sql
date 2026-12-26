-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- M18-06 S15: AI edits proposed by an open chat over MCP; an editor accepts or discards them.
CREATE TABLE IF NOT EXISTS ai_proposals (
  workspace_id     uuid NOT NULL,
  id               uuid NOT NULL DEFAULT uuidv7(),
  draft_id         uuid NOT NULL,
  base_revision    bigint NOT NULL,
  base_body_sha256 text NOT NULL,
  body_md          text NOT NULL,
  title            text,
  meta_description text,
  note             text,
  status           text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','discarded')),
  proposed_by      uuid NOT NULL REFERENCES users (id),
  decided_by       uuid REFERENCES users (id),
  decided_at       timestamptz,
  created_at       timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (workspace_id, id),
  FOREIGN KEY (workspace_id, draft_id) REFERENCES drafts (workspace_id, id) ON DELETE CASCADE
);

-- squawk-ignore require-concurrent-index-creation
CREATE INDEX IF NOT EXISTS ai_proposals_ws_draft_idx ON ai_proposals (workspace_id, draft_id, created_at);

GRANT SELECT, INSERT, UPDATE, DELETE ON ai_proposals TO app;
GRANT SELECT ON ai_proposals TO readonly;
GRANT SELECT, DELETE ON ai_proposals TO retention;

-- migrate:down
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS ai_proposals;
