-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- M18-05 / ADR-046: a workspace port uses a parent workspace's app when it has no key of its own.
CREATE TABLE IF NOT EXISTS workspace_integration_links (
  workspace_id        uuid NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
  port                text NOT NULL CHECK (port IN ('llm','news_search','extractor','keyword_provider','feed_source')),
  parent_workspace_id uuid NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
  created_by          uuid NOT NULL REFERENCES users (id),
  created_at          timestamptz NOT NULL DEFAULT now(),
  last_test_ok        boolean,
  last_tested_at      timestamptz,
  PRIMARY KEY (workspace_id, port),
  CHECK (workspace_id <> parent_workspace_id)
);

GRANT SELECT, INSERT, UPDATE, DELETE ON workspace_integration_links TO app;
GRANT SELECT ON workspace_integration_links TO readonly;

-- migrate:down
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS workspace_integration_links;
