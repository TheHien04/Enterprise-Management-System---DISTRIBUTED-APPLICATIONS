ALTER TABLE shipments
    ADD COLUMN IF NOT EXISTS transport_mode VARCHAR(20) NOT NULL DEFAULT 'NOT_SPECIFIED';

ALTER TABLE shipments
    ADD CONSTRAINT ck_shipments_transport_mode
    CHECK (transport_mode IN ('ROAD', 'RAIL', 'SEA', 'AIR', 'MULTIMODAL', 'NOT_SPECIFIED'));

CREATE TABLE IF NOT EXISTS shipment_claims (
    id UUID PRIMARY KEY,
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    claim_type VARCHAR(24) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
    description TEXT NOT NULL,
    resolution_note TEXT,
    submitted_by VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_shipment_claims_type CHECK (
        claim_type IN ('DAMAGE', 'DELAY', 'MISSING', 'DOCUMENT', 'OTHER')
    ),
    CONSTRAINT ck_shipment_claims_status CHECK (
        status IN ('OPEN', 'UNDER_REVIEW', 'NEED_INFORMATION', 'RESOLVED', 'REJECTED')
    )
);
CREATE INDEX IF NOT EXISTS ix_shipment_claims_shipment_created
    ON shipment_claims (shipment_id, created_at DESC);

CREATE TABLE IF NOT EXISTS shipment_documents (
    id UUID PRIMARY KEY,
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    document_type VARCHAR(32) NOT NULL,
    file_name VARCHAR(140) NOT NULL,
    object_key VARCHAR(512) NOT NULL UNIQUE,
    content_type VARCHAR(64) NOT NULL DEFAULT 'application/pdf',
    size_bytes INTEGER NOT NULL,
    uploaded_by VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_shipment_documents_type CHECK (
        document_type IN ('COMMERCIAL_INVOICE', 'PACKING_LIST', 'BILL_OF_LADING', 'PROOF_OF_DELIVERY', 'OTHER')
    ),
    CONSTRAINT ck_shipment_documents_pdf CHECK (content_type = 'application/pdf'),
    CONSTRAINT ck_shipment_documents_size CHECK (size_bytes BETWEEN 1 AND 10485760)
);
CREATE INDEX IF NOT EXISTS ix_shipment_documents_shipment_created
    ON shipment_documents (shipment_id, created_at DESC);
