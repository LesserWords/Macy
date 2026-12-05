-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- H1-05: keep the last rotated refresh hash so a replay revokes the grant (ADR-040).
ALTER TABLE mcp_oauth_grants ADD COLUMN IF NOT EXISTS previous_refresh_hash text;

-- migrate:down
-- squawk-ignore ban-drop-column
ALTER TABLE mcp_oauth_grants DROP COLUMN IF EXISTS previous_refresh_hash;
