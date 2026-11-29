ALTER TABLE notifications ADD COLUMN IF NOT EXISTS source_event_id VARCHAR(36);
CREATE UNIQUE INDEX IF NOT EXISTS uq_notifications_source_event_id ON notifications (source_event_id);
