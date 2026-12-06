-- Existing requests remain readable as legacy submissions; new requests require a verified
-- customer identity and persist that customer-master ID plus a name snapshot.
ALTER TABLE quote_requests
    ADD COLUMN IF NOT EXISTS customer_id UUID NULL;

CREATE INDEX IF NOT EXISTS ix_quote_requests_customer_created
    ON quote_requests (customer_id, created_at DESC);
