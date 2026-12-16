-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- ADR-049: DataForSEO is billed per task, not per keyword. Rows saved before the fix hold the old
-- per-keyword default (0.0005); charged once per task it under-records spend about 180 times.
-- A price the owner changed to another value is kept. Child rows (ADR-046) move with the parent
-- because the same statement rewrites every row at the old default.
UPDATE workspace_integrations
SET settings = jsonb_set(settings, '{unit_cost_usd}', '"0.09"')
WHERE plugin = 'dataforseo'
  AND port = 'keyword_provider'
  AND CASE
    WHEN settings ->> 'unit_cost_usd' ~ '^[0-9]+(\.[0-9]+)?$'
      THEN (settings ->> 'unit_cost_usd')::numeric
  END = 0.0005;

-- Before the fix, autocomplete estimates were cached under 'dataforseo' and were served as DataForSEO data.
-- A custom endpoint could also write rows that look real under the same key, and the rows carry no
-- endpoint marker. Drop them all: each term is bought once more (US$ 0.09 a task of up to 1000 terms).
DELETE FROM keyword_cache
WHERE provider = 'dataforseo';

-- migrate:down
-- Data fix; nothing to undo.
SELECT 1;
