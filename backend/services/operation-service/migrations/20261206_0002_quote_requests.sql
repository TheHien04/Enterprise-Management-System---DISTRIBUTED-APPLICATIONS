CREATE TABLE IF NOT EXISTS quote_requests (
    id UUID PRIMARY KEY,
    requester_user_id VARCHAR(128) NOT NULL,
    company_name VARCHAR(160) NOT NULL,
    origin_location_code VARCHAR(5) NOT NULL REFERENCES logistics_locations(code),
    destination_location_code VARCHAR(5) NOT NULL REFERENCES logistics_locations(code),
    transport_mode VARCHAR(20) NOT NULL,
    ready_date DATE NOT NULL,
    cargo_description TEXT NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'NEW',
    response_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_quote_requests_transport_mode CHECK (
        transport_mode IN ('ROAD', 'RAIL', 'SEA', 'AIR', 'MULTIMODAL')
    ),
    CONSTRAINT ck_quote_requests_status CHECK (
        status IN ('NEW', 'UNDER_REVIEW', 'RESPONDED', 'CLOSED')
    ),
    CONSTRAINT ck_quote_requests_route CHECK (
        origin_location_code <> destination_location_code
    )
);

CREATE INDEX IF NOT EXISTS ix_quote_requests_requester_created
    ON quote_requests (requester_user_id, created_at DESC);
