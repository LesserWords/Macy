-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- #316: a shared source is unique per industry pack and domain, a workspace source per
-- workspace and domain. Both indexes are narrower than or equal to the constraint they
-- replace for existing rows, so they build on any database that had it.
-- squawk-ignore require-concurrent-index-creation
CREATE UNIQUE INDEX IF NOT EXISTS sources_workspace_domain_key
  ON sources (workspace_id, domain) WHERE workspace_id IS NOT NULL;
-- squawk-ignore require-concurrent-index-creation
CREATE UNIQUE INDEX IF NOT EXISTS sources_pack_domain_key
  ON sources (industry_pack, domain) WHERE workspace_id IS NULL;
-- squawk-ignore ban-drop-constraint
ALTER TABLE sources DROP CONSTRAINT IF EXISTS sources_workspace_id_domain_key;

-- migrate:down
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- Fails while two packs hold one domain: remove the extra shared rows first.
-- squawk-ignore disallowed-unique-constraint
ALTER TABLE sources ADD CONSTRAINT sources_workspace_id_domain_key
  UNIQUE NULLS NOT DISTINCT (workspace_id, domain);
-- squawk-ignore require-concurrent-index-deletion
DROP INDEX IF EXISTS sources_workspace_domain_key;
-- squawk-ignore require-concurrent-index-deletion
DROP INDEX IF EXISTS sources_pack_domain_key;
