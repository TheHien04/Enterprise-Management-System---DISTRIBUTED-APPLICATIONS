# Course demo overlay

This overlay is for an isolated classroom environment. It enables `DEMO_MODE` and the bundled demo login flow. Do not expose it to the public internet or use its demo accounts as production identity management.

The overlay intentionally does not contain Kubernetes Secret manifests. Before applying it, provision these Secret objects from a secrets manager or protected files:

- `udpt-auth-secret`: JWT signing key, gateway assertion key, internal service-auth keys, and service-scoped keys referenced by the base Deployments.
- `postgres-secret`: `POSTGRES_PASSWORD` plus one password key per service database: `CONTRACT_DB_PASSWORD`, `PRICING_DB_PASSWORD`, `OPERATION_DB_PASSWORD`, `BILLING_DB_PASSWORD`, `WORKFLOW_DB_PASSWORD`, `NOTIFICATION_DB_PASSWORD`, `AUDIT_DB_PASSWORD`, and `ESIGN_DB_PASSWORD`.
- `redis-secret`: the `REDIS_PASSWORD` key.
- `minio-secret`: the object-storage credentials referenced by the base Deployments (`MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `RUSTFS_ACCESS_KEY`, and `RUSTFS_SECRET_KEY`).

Generate independent random values of at least 32 bytes for signing and service-auth keys. Keep any env files outside the repository with restrictive filesystem permissions; create the Kubernetes Secrets through your cluster's approved secret-management process. Never put real secret values in a manifest, command history, pull request, or chat. Rotate every demo key that was previously checked into this overlay before sharing or deploying it.

For the database and Redis password values, use independent URL-safe hexadecimal strings (for example, 32 random bytes encoded as 64 hex characters); the coursework deployment forms connection URLs from these values. The PostgreSQL bootstrap Job creates one login role per service and limits each service to its own database. The Job retries while PostgreSQL becomes ready, and app init containers wait until their service role can log in to its own database.

For a shared or production deployment, use a separate overlay that sets `DEMO_MODE=false`, removes the demo auth patch, configures a real identity provider, uses managed Postgres and object storage with TLS, and sources secrets from a managed secret store. This course overlay is not a production deployment profile.
