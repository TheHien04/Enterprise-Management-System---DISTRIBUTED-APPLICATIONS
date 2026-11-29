ALTER TABLE workflow_instances ADD COLUMN IF NOT EXISTS current_assignee_user_id VARCHAR(64);
