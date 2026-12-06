# Shipment document operations

Shipment documents are private PDF objects. Operations uploads are limited to 10 MiB and are not written to object storage until the configured malware scanner returns a clean result. Missing scanner configuration, connection failures, timeouts, or invalid scanner responses fail closed with HTTP 503; a detected threat is rejected with HTTP 422. Download responses are private and set `nosniff`.

## Start the optional ClamAV service

The Compose antivirus profile uses the official multi-architecture `clamav/clamav:1.4.7-debian13-slim` image pinned to its manifest digest, supports ARM64 and AMD64, keeps its signature database in the `clamav_data` volume, and does not publish the ClamAV port to the host. Start it with the application stack using:

```sh
CLAMAV_HOST=clamav docker compose --profile antivirus up -d --build
```

The scanner uses ClamAV's INSTREAM protocol over the private Compose network on TCP 3310. ClamAV TCP traffic is unencrypted, so keep the scanner on a trusted network and do not publish that port. ClamAV publishes multi-architecture Debian images for ARM64 and AMD64; its official image documentation describes the TCP listener and warns about exposing it beyond a trusted network: [image tags](https://hub.docker.com/r/clamav/clamav/tags), [official Docker guidance](https://github.com/Cisco-Talos/clamav-documentation/blob/main/src/manual/Installing/Docker.md).

If the scanner profile is not enabled, document uploads intentionally fail closed. For another deployment, set `CLAMAV_HOST`, `CLAMAV_PORT`, and `CLAMAV_TIMEOUT_SECONDS` to a private, monitored ClamAV endpoint. An antivirus service is a malware screening control, not a guarantee that a document is safe; keep authorization, file-size limits, private object access, and endpoint protection in place.

## Reconcile orphaned object-store files

The upload route attempts to remove its stored object if inserting the database record fails. This maintenance command also finds older objects with no `shipment_documents` database record, including objects left by a process crash between object storage and PostgreSQL writes.

Run a dry run first:

```sh
docker compose exec operation-service python scripts/reconcile_shipment_documents.py
```

The default grace period is 48 hours; it cannot be set below 24 hours. Review the printed object keys and confirm the database and storage endpoints before deleting. The explicit deletion command is:

```sh
docker compose exec operation-service python scripts/reconcile_shipment_documents.py --apply
```

The script removes only objects that are unreferenced in the Operations database and older than the grace period. It does not delete database rows or referenced objects. Back up RustFS/MinIO data independently before enabling this cleanup in a real environment; the PostgreSQL backup scripts do not include object contents.

## Customer shipment pagination

The customer shipment endpoint returns at most 50 rows per request by default, supports `limit` up to 100 and a bounded `offset`, and reports `has_more` and `next_offset`. The portal loads subsequent pages on demand. This avoids the former silent 200-row ceiling and bounds the event lookup to the current page. For very large tenants, replace offset pagination with a stable keyset cursor and add tenant-specific retention/index monitoring.

## Bounded read-only load smoke check

With an isolated local demo stack running, `make test-load` runs a two-user, one-minute read-only check against the authenticated location search. Its default pacing stays below the demo account's gateway rate limit. Override `VUS`, `DURATION`, `BASE_URL`, and `DEMO_USERNAME` only for an isolated test environment with a known rate-limit and capacity profile. The script has conservative smoke thresholds (under 1% failed requests and p95 under one second); it is a regression signal for this local setup, not a production capacity target. Do not point it at a public or production service without a separately approved load-test window and target.
