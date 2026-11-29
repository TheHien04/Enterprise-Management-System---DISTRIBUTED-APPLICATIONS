CREATE TABLE IF NOT EXISTS workflow_status_deliveries (
    id UUID PRIMARY KEY,
    workflow_id UUID NOT NULL REFERENCES workflow_instances(id) ON DELETE RESTRICT,
    workflow_version INTEGER NOT NULL,
    document_type VARCHAR(64) NOT NULL,
    document_id VARCHAR(64) NOT NULL,
    workflow_status VARCHAR(32) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    lease_expires_at TIMESTAMPTZ,
    last_error_type VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    delivered_at TIMESTAMPTZ,
    CONSTRAINT uq_workflow_status_delivery_version UNIQUE (workflow_id, workflow_version),
    CONSTRAINT ck_workflow_status_delivery_status CHECK
        (status IN ('PENDING', 'PROCESSING', 'DELIVERED', 'DEAD_LETTER'))
);
CREATE INDEX IF NOT EXISTS ix_workflow_status_delivery_due
    ON workflow_status_deliveries (status, next_attempt_at);
CREATE INDEX IF NOT EXISTS ix_workflow_status_deliveries_workflow_id
    ON workflow_status_deliveries (workflow_id);
