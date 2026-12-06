CREATE TABLE IF NOT EXISTS customer_portal_accounts (
    id UUID PRIMARY KEY,
    customer_id UUID NOT NULL REFERENCES customers(id),
    oidc_subject VARCHAR(128) NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    verified_by VARCHAR(128) NOT NULL,
    verification_note TEXT NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_customer_portal_accounts_customer
    ON customer_portal_accounts (customer_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_customer_portal_accounts_active_subject
    ON customer_portal_accounts (oidc_subject)
    WHERE active = TRUE;
