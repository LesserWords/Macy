-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- squawk-ignore ban-drop-constraint
ALTER TABLE memberships DROP CONSTRAINT IF EXISTS memberships_role_check;

ALTER TABLE memberships
  ADD CONSTRAINT memberships_role_check
  CHECK (role IN ('owner', 'admin', 'editor', 'viewer')) NOT VALID;

ALTER TABLE memberships
  VALIDATE CONSTRAINT memberships_role_check;

-- migrate:down
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- squawk-ignore ban-drop-constraint
ALTER TABLE memberships DROP CONSTRAINT IF EXISTS memberships_role_check;

ALTER TABLE memberships
  ADD CONSTRAINT memberships_role_check
  CHECK (role = 'owner') NOT VALID;

ALTER TABLE memberships
  VALIDATE CONSTRAINT memberships_role_check;
