-- migrate:up
SET lock_timeout = '2s';
SET statement_timeout = '10s';

-- M18-02: editorial review of a draft revision that passed the rubric (1:1 per revision).
CREATE TABLE IF NOT EXISTS review_reports (
  workspace_id      uuid NOT NULL,
  draft_id          uuid NOT NULL,
  verdict           text NOT NULL CHECK (verdict IN ('pass','revision','reject')),
  findings          jsonb NOT NULL DEFAULT '[]',
  human_input_notes jsonb NOT NULL DEFAULT '[]',
  sameness          jsonb NOT NULL DEFAULT '{}',
  serp_digest       jsonb,
  reviewer_model    text NOT NULL,
  prompt_version    text NOT NULL,
  created_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (draft_id),
  FOREIGN KEY (workspace_id, draft_id) REFERENCES drafts (workspace_id, id) ON DELETE CASCADE
);

GRANT SELECT, INSERT, UPDATE, DELETE ON review_reports TO app;
GRANT SELECT ON review_reports TO readonly;

-- migrate:down
-- squawk-ignore ban-drop-table
DROP TABLE IF EXISTS review_reports;
