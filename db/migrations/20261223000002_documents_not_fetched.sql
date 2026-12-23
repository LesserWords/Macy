-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- #296: a document whose text a caller supplied says that Macy did not fetch it.
-- Rows stored before keep their status: no column tells which of them Macy fetched.
-- squawk-ignore ban-drop-constraint
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_fetch_status_check;
ALTER TABLE documents ADD CONSTRAINT documents_fetch_status_check CHECK (
  fetch_status IN ('ok', 'http_error', 'blocked', 'extraction_failed', 'paywalled', 'not_fetched')
) NOT VALID;
ALTER TABLE documents VALIDATE CONSTRAINT documents_fetch_status_check;

-- migrate:down
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- Fails while a document has the new status: decide per row what it becomes first.
-- squawk-ignore ban-drop-constraint
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_fetch_status_check;
ALTER TABLE documents ADD CONSTRAINT documents_fetch_status_check CHECK (
  fetch_status IN ('ok', 'http_error', 'blocked', 'extraction_failed', 'paywalled')
) NOT VALID;
ALTER TABLE documents VALIDATE CONSTRAINT documents_fetch_status_check;
