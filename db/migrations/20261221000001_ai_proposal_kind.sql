-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- M18-06 S8c (#211): an open-chat proposal is a draft edit or a new prompt for one image slot.
ALTER TABLE ai_proposals ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'draft_edit';
ALTER TABLE ai_proposals ADD COLUMN IF NOT EXISTS slot_id text;
-- squawk-ignore ban-drop-constraint
ALTER TABLE ai_proposals DROP CONSTRAINT IF EXISTS ai_proposals_kind_slot_check;
ALTER TABLE ai_proposals ADD CONSTRAINT ai_proposals_kind_slot_check
  CHECK (kind IN ('draft_edit', 'image_prompt') AND (kind = 'image_prompt') = (slot_id IS NOT NULL))
  NOT VALID;
ALTER TABLE ai_proposals VALIDATE CONSTRAINT ai_proposals_kind_slot_check;

-- migrate:down
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- squawk-ignore ban-drop-constraint
ALTER TABLE ai_proposals DROP CONSTRAINT IF EXISTS ai_proposals_kind_slot_check;
-- squawk-ignore ban-drop-column
ALTER TABLE ai_proposals DROP COLUMN IF EXISTS slot_id;
-- squawk-ignore ban-drop-column
ALTER TABLE ai_proposals DROP COLUMN IF EXISTS kind;
