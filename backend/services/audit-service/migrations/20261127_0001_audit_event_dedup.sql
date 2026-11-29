ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS source_event_id VARCHAR(36);
CREATE UNIQUE INDEX IF NOT EXISTS uq_audit_logs_source_event_id ON audit_logs (source_event_id);
