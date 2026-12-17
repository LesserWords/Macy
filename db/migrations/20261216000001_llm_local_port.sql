-- migrate:up
-- M18-06 S5 / ADR-047: optional `llm_local` port (per workspace, never inherited).
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- squawk-ignore ban-drop-constraint
ALTER TABLE workspace_integrations DROP CONSTRAINT IF EXISTS workspace_integrations_port_check;

ALTER TABLE workspace_integrations
  ADD CONSTRAINT workspace_integrations_port_check
  CHECK (port IN ('llm','llm_local','feed_source','news_search','extractor',
                  'keyword_provider','publisher','analytics_source')) NOT VALID;

ALTER TABLE workspace_integrations
  VALIDATE CONSTRAINT workspace_integrations_port_check;

-- migrate:down
SET lock_timeout = '2s';
SET statement_timeout = '10s';

DELETE FROM workspace_integrations WHERE port = 'llm_local';

-- squawk-ignore ban-drop-constraint
ALTER TABLE workspace_integrations DROP CONSTRAINT IF EXISTS workspace_integrations_port_check;

ALTER TABLE workspace_integrations
  ADD CONSTRAINT workspace_integrations_port_check
  CHECK (port IN ('llm','feed_source','news_search','extractor',
                  'keyword_provider','publisher','analytics_source')) NOT VALID;

ALTER TABLE workspace_integrations
  VALIDATE CONSTRAINT workspace_integrations_port_check;
