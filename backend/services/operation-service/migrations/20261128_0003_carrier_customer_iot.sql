ALTER TABLE shipments ADD COLUMN IF NOT EXISTS customer_user_id VARCHAR(128);
CREATE INDEX IF NOT EXISTS ix_shipments_customer_user_id ON shipments (customer_user_id);

CREATE TABLE IF NOT EXISTS reefer_devices (
    id UUID PRIMARY KEY,
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    device_reference VARCHAR(64) NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    minimum_temperature_c NUMERIC(6, 2) NOT NULL,
    maximum_temperature_c NUMERIC(6, 2) NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ,
    CONSTRAINT uq_reefer_devices_reference UNIQUE (device_reference),
    CONSTRAINT ck_reefer_devices_temperature_range CHECK (
        minimum_temperature_c < maximum_temperature_c
        AND minimum_temperature_c >= -80
        AND maximum_temperature_c <= 80
    )
);
CREATE INDEX IF NOT EXISTS ix_reefer_devices_shipment_id ON reefer_devices (shipment_id);

CREATE TABLE IF NOT EXISTS reefer_readings (
    id UUID PRIMARY KEY,
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES reefer_devices(id) ON DELETE CASCADE,
    source_event_id VARCHAR(128) NOT NULL,
    temperature_c NUMERIC(6, 2) NOT NULL,
    humidity_pct NUMERIC(5, 2),
    observed_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_reefer_reading_device_event UNIQUE (device_id, source_event_id),
    CONSTRAINT ck_reefer_reading_temperature CHECK (temperature_c BETWEEN -80 AND 80),
    CONSTRAINT ck_reefer_reading_humidity CHECK (
        humidity_pct IS NULL OR humidity_pct BETWEEN 0 AND 100
    )
);
CREATE INDEX IF NOT EXISTS ix_reefer_readings_shipment_observed
    ON reefer_readings (shipment_id, observed_at DESC);
