CREATE TABLE IF NOT EXISTS shipments (
    id UUID PRIMARY KEY,
    shipment_reference VARCHAR(64) NOT NULL,
    carrier_name VARCHAR(100) NOT NULL,
    tracking_reference VARCHAR(100) NOT NULL,
    customer_reference VARCHAR(100),
    origin_location_code VARCHAR(5) NOT NULL REFERENCES logistics_locations(code),
    destination_location_code VARCHAR(5) NOT NULL REFERENCES logistics_locations(code),
    planned_departure_at TIMESTAMPTZ NOT NULL,
    planned_arrival_at TIMESTAMPTZ NOT NULL,
    priority VARCHAR(16) NOT NULL DEFAULT 'STANDARD',
    created_by VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_shipments_reference UNIQUE (shipment_reference),
    CONSTRAINT ck_shipments_priority CHECK (priority IN ('STANDARD', 'HIGH', 'CRITICAL')),
    CONSTRAINT ck_shipments_route CHECK (origin_location_code <> destination_location_code),
    CONSTRAINT ck_shipments_schedule CHECK (planned_arrival_at > planned_departure_at)
);

CREATE INDEX IF NOT EXISTS ix_shipments_created_at ON shipments (created_at);
CREATE INDEX IF NOT EXISTS ix_shipments_origin_destination ON shipments (origin_location_code, destination_location_code);
CREATE INDEX IF NOT EXISTS ix_shipments_tracking_reference ON shipments (tracking_reference);

CREATE TABLE IF NOT EXISTS shipment_events (
    id UUID PRIMARY KEY,
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    event_type VARCHAR(16) NOT NULL,
    event_classifier_code VARCHAR(3) NOT NULL,
    event_code VARCHAR(4) NOT NULL,
    milestone VARCHAR(24) NOT NULL,
    event_datetime TIMESTAMPTZ NOT NULL,
    event_location_code VARCHAR(5) REFERENCES logistics_locations(code),
    description VARCHAR(500) NOT NULL,
    source_provider VARCHAR(24) NOT NULL DEFAULT 'MANUAL',
    provider_event_id VARCHAR(128),
    created_by VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_shipment_event_provider_id UNIQUE (source_provider, provider_event_id),
    CONSTRAINT ck_shipment_event_type CHECK (event_type IN ('SHIPMENT', 'TRANSPORT', 'EQUIPMENT')),
    CONSTRAINT ck_shipment_event_classifier CHECK (event_classifier_code IN ('ACT', 'PLN', 'EST')),
    CONSTRAINT ck_shipment_event_milestone CHECK (
        milestone IN ('BOOKED', 'PICKED_UP', 'DEPARTED', 'ARRIVED', 'DELIVERED',
                      'EXCEPTION', 'CUSTOMS_HOLD', 'CANCELLED', 'OTHER')
    )
);

CREATE INDEX IF NOT EXISTS ix_shipment_events_shipment_time ON shipment_events (shipment_id, event_datetime DESC);
