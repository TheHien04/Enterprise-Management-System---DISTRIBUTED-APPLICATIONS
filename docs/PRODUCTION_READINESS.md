# Production readiness assessment

## Current verdict

This repository is suitable for a local coursework demonstration and controlled evaluation. It is not yet safe to operate as a real enterprise system on a public or shared network, or to hold real customer, contract, or billing data. No code-only review can certify a deployment without its target environment, identity provider, data-retention rules, and operational ownership.

## Latest verification snapshot (2026-12-06)

| Check | Result |
|---|---|
| Backend unit and integration suites | Strict isolated-stack run: **218 passed** (199 unit and 19 integration). Includes workflow RBAC and approval paths, multipart identity handling, shipment-document upload/download through MinIO, and a real ClamAV scan. |
| Demo fixture isolation | Contract, pricing, billing, and operations fixture seeders and legacy supplemental billing fixture prices are disabled when `DEMO_MODE=false`. Existing demo rows in a previously seeded database are not deleted automatically and must be reviewed before using that database outside the demo. |
| Authentication fix | Workflow Service now installs the shared request-auth middleware; gateway assertions are verified against the intended target service before identity reaches route dependencies. Integration and unit tests cover workflow access and service-bound signatures. |
| Frontend tests and build | 54 tests passed across 20 files; TypeScript and `npm run build` passed. The frontend was unchanged by this backend fix. |
| Browser and accessibility smoke | Five Playwright role/landing flows passed at the preceding frontend checkpoint. The browser suite was not rerun in this backend-only change. |
| Shipment document scanning/storage | Official ClamAV image is pinned by manifest digest and runs on ARM64/AMD64. ClamAV detected the EICAR test signature; the integration flow uploaded a clean PDF, downloaded identical bytes, and checked private/no-store and nosniff headers. MinIO reconciliation found the `shipment-documents` bucket and zero unreferenced objects older than 48 hours. |
| Local API load smoke | 1,000 read-only location requests at concurrency 10: 1,000/1,000 succeeded; 487.67 requests/s, p95 35.4 ms, p99 55.8 ms on this local Docker stack. This is not a production capacity result. |
| Local PostgreSQL restore rehearsal | Backed up all eight service databases with SHA-256 manifests while application writers were stopped; restored all eight, verified the operation dataset marker returned from 0 to 1, and restarted the gateway successfully. Observed restore command duration was 1 second on this local environment. The backup explicitly excludes MinIO, Kafka, Redis, secrets, and images. |
| Docker Desktop | Reinstalled from Docker's official Apple Silicon distribution. Installed Docker Desktop 4.101.0 passed strict code-signature and Gatekeeper notarization checks; Docker Engine 29.10.1 is reachable. |
| CI token scope | GitHub Actions requests `contents: read`; checkout steps do not persist the token in the workspace. |
| Python and runtime checks | Ruff check and format passed for the backend Python sources; `compileall`, Docker Compose config validation, backup/restore shell syntax, and `git diff --check` passed. |
| Dependency scans | Latest available scan recorded 0 npm audit vulnerabilities, no known advisories for audited third-party Python packages, and 0 Bandit medium/high findings. The two local editable Python packages are outside PyPI advisory coverage. |
| Not covered | Independent penetration testing, production-scale/load-target testing, HA failover and recovery rehearsal, customer-data deployment controls, and live FedEx/VNPT/IoT provider validation remain outstanding. |

These are local coursework-demo checks, not a production-readiness certification. The isolated Compose stack is single-instance and has been stopped after verification. The restored PostgreSQL snapshot does not include object storage, Kafka, Redis, secrets, or images; coordinated recovery for those systems and a rehearsal on the actual redundant target are still required. A green local test suite or smoke benchmark does not prove production readiness or zero defects.

## Gateway hardening delta (2026-11-29)

| Change/check | Result |
|---|---|
| Request correlation | Gateway and service middleware validate or create UUID request IDs, return them in `X-Request-ID`, and log method/path/status/duration without query strings or bodies. IDs propagate through gateway proxy calls and signed internal service requests; they are diagnostic only. |
| Gateway HTTP lifecycle | Gateway-to-service requests reuse a bounded keep-alive `httpx` client with explicit connect/pool timeouts; webhook forwarding uses shorter request timeouts. The FedEx gateway test now exercises the shared client boundary. |
| Production config guard | Gateway startup rejects `ENV=production` if demo auth/debug/sample JWT values are enabled, CORS is not HTTPS-only, insecure OIDC transport is enabled, or Redis lacks TLS/authentication. This is a narrow fail-fast guard, not validation of every service or deployment control. |
| Backend verification at that earlier gateway-hardening checkpoint | `env -u DEBUG ./.venv/bin/pytest backend/tests/unit -q` — 141 passed. The host exports non-boolean `DEBUG=release`; it was unset for the test process and the project `.env` was not changed. |
| Frontend/static verification at that checkpoint | 44 frontend tests passed; production build passed. Ruff check/format, Python compile, and `git diff --check` passed. |
| Integration retest | Not run after this delta: Docker API access was denied (`permission denied` on the local Docker socket). The earlier isolated Compose result above does not cover these latest middleware/client changes. |

These changes improve request diagnostics and connection reuse. They do not add distributed trace spans or prove behavior against a newly rebuilt full stack. The production guard covers the API Gateway only; apply and validate environment policy for every service in the actual deployment.

## DLQ observability delta (2026-11-29)

At the earlier DLQ-observability checkpoint, the gateway was changed to query Kafka topic metadata and read beginning/end offsets for the consumer DLQ topic. The observability page shows the number of **retained** DLQ records alongside the existing process-local counter. The retained count is durable broker state, but it includes records already replayed because replay preserves history; it is not a count of unresolved failures. That checkpoint had 141 backend unit tests and 44 frontend tests passing. A live broker probe could not be rerun because Docker API access was unavailable. The probe currently uses the demo Kafka PLAINTEXT connection settings; a secured managed Kafka deployment needs explicit TLS/SASL client configuration before this metric can be used there.

## Durable workflow callback delta (2026-11-29)

The workflow decision and its document-status callback are now stored in one local Workflow Service PostgreSQL transaction. A background relay claims callbacks with a 45-second lease and `SKIP LOCKED`, retries signed owner-service REST calls with persistent bounded backoff (2 seconds to 1 hour, 12 attempts), moves exhausted records to `DEAD_LETTER`, and exposes pending/age/dead-letter metrics. Admin-only replay is audit logged. This is at-least-once forward recovery for one callback path; it does not add a general Saga coordinator or compensation.

After this change, 153 backend unit tests passed, including 11 workflow callback unit cases; 45 frontend tests passed, including callback dead-letter visibility and Admin-only replay; the frontend production build, Ruff, format check (288 Python files), `compileall`, Compose validation, Kustomize renders and `git diff --check` passed. The billing integration scenario now waits up to 15 seconds for the asynchronous approval callback. The fresh-stack integration suite was **not run** because Docker API access returned `permission denied`; therefore the new migration, real PostgreSQL locking/lease behavior, callback HTTP path and Admin replay route still need a fresh isolated-stack run. The frontend remains stopped by the user's earlier request and no demo records were changed in this work.

## Required gates before real use

| Area | Current state | Required before production |
|---|---|---|
| Identity and access | Demo users use `password = username` and are disabled outside `DEMO_MODE`. The gateway now supports RS256 OIDC access-token verification with discovery/JWKS caching; the SPA uses Authorization Code + PKCE, token memory storage, explicit role mapping, and configurable workflow subject IDs. | Configure the organisation's issuer, API audience, public SPA client, signed role claim, MFA and account lifecycle; review role/assignee mappings with business owners and verify redirects with the real tenant. |
| Secrets and transport | Compose and `.env.example` contain local demo values. The Kustomize base defaults `DEMO_MODE=false` and expects externally provisioned secrets; the `course-demo` overlay no longer includes Secret manifests and still enables demo login. Production service pods receive only their own gateway assertion key, internal signing key, and caller keys they must verify. | Store unique keys in a managed secret store, rotate all values previously exposed in the demo overlay, terminate TLS, and configure production ingress and trusted origins. |
| Service boundary security | Every service API checks a request-bound gateway assertion or signed service assertion. Assertions bind the query and body digest and carry a signed one-time nonce; Redis atomically consumes each nonce for the 60-second assertion window, and requests fail closed with 503 if the replay store is unavailable. Internal calls are allowlisted by caller, target, method, and path. The gateway and every service cap request bodies before buffering them (1 MiB for ordinary API requests, 2 MiB for FedEx AIV callbacks, and 11 MiB for attachment multipart requests; PDF files themselves are limited to 10 MiB). Compose/course demo Redis now requires a password; Kubernetes also restricts Redis ingress to the app pods. All allowed pods still share one Redis credential, and the gateway does not apply a universal IP rate limit to every unauthenticated auth/token request. Kubernetes has a Redis ingress NetworkPolicy, but no deny-by-default service network policy or service mTLS. | Use per-service Redis ACLs/key namespaces, external ingress/WAF throttling for unauthenticated traffic, complete target-cluster NetworkPolicies or service mTLS, key rotation, and target-cluster validation. Consider workload identity or target-specific caller-to-receiver keys for stronger isolation. |
| Schema changes | Startup records a per-service schema version, creates missing baseline tables once, and applies ordered SQL migrations under a PostgreSQL advisory lock. Existing ad-hoc column updates have been moved into migration files. | Add a migration for every future schema change; rehearse upgrades and rollback/forward recovery against production-like snapshots before release. |
| Audit/event delivery | User mutations carry authenticated actor IDs; audit events are inserted into the emitting service's transactional outbox. The producer requests `acks=all` and enables idempotent publishing within its producer session; consumers deduplicate by event ID. Publish retries are bounded (2 seconds to 1 hour, up to 30 attempts). Consumer handlers retry three times, then write the original record to a consumer DLQ before committing its source offset; replay requires explicit `--apply`, a bounded event ID, and duplicate-tolerant consumers. Repeated replay can publish duplicates. This is not exactly-once processing, DLQ metrics are process-local, and the one-broker demo cannot tolerate broker loss. | Provision topics with deployment-specific replication, retention and ACLs; add durable replay audit/approval and external alerting; validate both DLQs under broker/database failover before relying on them for regulated records. |
| Availability | Demo topology runs single PostgreSQL, Redis, and Kafka instances; Kubernetes app replicas are set to one. Timestamped PostgreSQL backup and explicit-confirm restore scripts cover the eight service databases, with checksums and an optional writer-quiesce mode. | Select managed or clustered services, define RPO/RTO, independently back up MinIO/Kafka/configuration, and rehearse restore/failover on the target environment. |
| Distributed workflows | Workflow decisions and document-status callback rows now commit atomically in the Workflow Service database. A leased `FOR UPDATE SKIP LOCKED` relay retries signed owner-service callbacks with persisted 2-second-to-1-hour backoff, up to 12 attempts; it exposes pending/age/dead-letter metrics and supports audited Admin replay. This provides at-least-once forward recovery for the callback path, not a general Saga, cross-service transaction, or compensation. The owning document can be briefly stale after a workflow decision; workflow start and several reads still use synchronous REST. | Run fresh-stack integration and restart/failure tests for callback owner-commit/response-loss, multiple relay replicas, lease expiry and replay. Add versioned stale-callback protection/reconciliation before relying on repeated workflow generations; define deployment-specific circuit-breakers and SLO alerting. General business compensation remains a product-specific design task. |
| Electronic signatures | `mock` completion is gated by `DEMO_MODE`. A fail-closed VNPT eContract adapter boundary and configuration names are present, but the account-specific API workflow, authenticated callback, signed-file retrieval, and vendor testing are not implemented. | Register for a VNPT test account, implement and test its licensed API workflow and callbacks, complete vendor/user acceptance, then provision production credentials and retain legal evidence. |
| Shipment visibility | FedEx Basic Integrated Visibility snapshots and an HMAC-authenticated Advanced Integrated Visibility callback are implemented; AIV normalizes `scanEvent`, `previousEvents`, and ETA updates with event deduplication. On-demand Open-Meteo destination forecasts add a separate threshold-based weather context. Admins can map an OIDC subject to shipment access and separately link it to a customer-master account with an audit reference; customer routes enforce per-subject scope, and Notification Service sends sanitized in-app updates. Hashed-token reefer provisioning/rotation/revocation and timestamp/idempotency/range checks are implemented. | Add an eligible FedEx tenant/subscription and run FedEx's callback test plus contract tests; no licensed tenant has verified delivery. Validate the admin's out-of-band identity process against the real IdP/customer; the app does not query the IdP directory. Add external email/SMS only with consent and delivery handling. Validate telemetry against real hardware and cargo SOP. Weather context is a point forecast, not route-wide risk or ETA prediction; its commercial use depends on current Open-Meteo terms. DCSA conformance and proof-of-delivery evidence are absent. |
| Customer quote intake and identity | Contract Service owns an audited OIDC-subject-to-customer-master mapping with Admin-only create/list/revoke operations and an active-subject uniqueness constraint. Operations resolves each quote requester over short-lived HMAC-signed internal HTTP and snapshots the customer-master ID/name; unlinked, suspended, or unavailable lookups fail closed. Browser-submitted company names are rejected. Quote briefs now store optional package count, gross weight, volume, dangerous-goods status, and handling notes as validated fields for Sales review; legacy requests remain marked unverified. | This is an Admin-recorded out-of-band attestation, not a direct IdP or legal-identity check. There is no public registration. Provision the `INTERNAL_AUTH_KEY_OPERATION_SERVICE` receiver secret for Contract Service (and the matching signer key for Operation Service). Quote intake still does not return prices, reserve capacity, or book a carrier; this project has no route/quantity-based rating or capacity service. A real carrier tenant and verified commercial rules are required before implementing those steps. |
| Reference data | The operation service imports a pinned, checksummed UN/LOCODE 2025-1 reference CSV, validates selectable status, and requires road function 3 at both ends of DV004 routes. The dataset reuse license is unconfirmed; new shipment records are user-entered and no tracking event feed is seeded. | Obtain written data reuse permission/clarification and define update cadence before commercial/production use; replace synthetic customers and transactions with governed, consented business data before real use. |
| Observability | Director/Admin Event Observatory aggregates HTTP liveness, Redis PING, Kafka protocol/metadata access, transactional outbox counts, approximate Audit/Notification consumer lag, request IDs in logs, and retained records in the consumer DLQ topic. | Add distributed trace spans, broker replication/ISR metrics, a durable unresolved/replayed state for DLQ events, full dependency readiness checks, alerting, and incident runbooks. The UI probe does not prove end-to-end event delivery. |
| Security validation | Unit tests exercise OIDC signature, audience, algorithm, role mapping, request-size boundaries, service assertions, RBAC and configured workflow identities. Python/npm dependency audits and Bandit are wired into CI. | Run a scoped penetration test and container image scanning, complete threat modeling and audit-retention review, and verify controls on the chosen deployment. |
| Delivery | Local Compose and Kubernetes manifests use demo image names and values. | Build immutable versioned images, publish to a private registry, scan/sign them, and maintain separate environment overlays with external secrets. |

## Gateway and consumer-replay hardening (2026-12-06)

| Check | Result |
|---|---|
| Backend unit suite | 186 passed. Added regression cases for atomic Redis rate limits, Redis errors/timeouts and pool shutdown, bodyless/binary idempotent responses, notification recipient validation, and safe DLQ replay. |
| Frontend | 48 tests passed across 19 files; TypeScript and Vite production build passed. No frontend files changed in this hardening delta. |
| Static checks | Ruff lint and format checks across 298 Python files, Python `compileall`, and `git diff --check` passed. |
| Live integration | Not run. Docker and the local stack remain unavailable/stopped; no migration or live Redis/Kafka behavior was exercised in this delta. |

Gateway rate-limit counters now increment and receive expiry in one Redis Lua operation, fail closed with a bounded 503 when Redis is unavailable, and close the shared Redis pool during application shutdown. Idempotency cache replays preserve response bytes, safe headers, and no-body statuses; the cache remains volatile, best-effort Redis state and does not prevent duplicates if the downstream commits but cache persistence fails or Redis data is lost. The consumer DLQ replay tool now refuses events without a bounded event ID and reports malformed records with their Kafka partition and offset. These changes improve local failure handling; they do not provide exactly-once processing or replace a broker/database integration run.

## Scoped customer-master and quote verification (2026-12-06)

| Check | Result |
|---|---|
| Identity/quote unit tests | 33 passed across quote schema, customer-master client, identity schema validation, and customer mapping RBAC. |
| Backend unit suite | 165 passed. The workspace `.venv` was missing service runtime packages; installing the already-declared Contract and Operations requirements resolved test collection. |
| Frontend | 48 tests across 19 files passed; TypeScript production build passed. |
| Service imports | Contract Service and Operations Service application modules imported successfully with placeholder database settings; no connection or lifespan was started. |
| Static/config checks | Ruff check and format checks on changed Python files, Python compileall, `git diff --check`, `docker compose config --quiet`, and both Kubernetes Kustomize renders passed. |
| Live stack and browser | Not run. The local web/service stack remains stopped; migrations are pending until the next stack startup. |

## External environment gate check (2026-12-06; refreshed)

| Gate | Result |
|---|---|
| Docker and database | Docker Desktop 4.101.0 installed from the official Apple Silicon distribution; strict signature verification and Gatekeeper notarization passed. The isolated Compose stack booted, migrations completed, and was torn down after testing. |
| Provider credentials | Prior local configuration inspection found no FedEx AIV/Basic API, VNPT, SMTP, or Twilio credentials. No provider call was made. A real tenant remains necessary to validate the integration contract. |
| Security tooling | `npm audit`, `pip-audit --local`, and Bandit ran successfully. Semgrep/Trivy image scanning and an independent penetration test remain outstanding. |
| Operational evidence | Five browser role/landing flows passed at the preceding frontend checkpoint. The local 1,000-request read-only smoke and eight-database PostgreSQL restore rehearsal passed on a single-node test stack. Production-scale load, HA failover/restore, and provider checks still require the actual target, tenants, credentials, and approved test scope. |

## Previous local stack verification (2026-11-28)

The project had previously been exercised against the local Docker Compose stack through its IPv4 loopback gateway. Those results describe that earlier verification point, not the latest review changes below. Integration tests used the configured local database and synthetic demo fixtures; this is application verification, not a production deployment rehearsal. CI sets `UDPT_REQUIRE_INTEGRATION=true`, so a missing gateway or unmet scenario precondition fails the job instead of silently skipping that scenario. A fresh CI database is required for SC-06 because the persistent local demo has already signed every seeded billing period.

| Check | Result |
|---|---|
| `pytest backend/tests -q -rs` | 81 passed, 1 state-dependent skip. The skip is SC-06 because every seeded 2026 billing period is already signed in the persistent local demo database; a fresh CI stack is needed to exercise failure and retry. The remaining integration checks include route validation, notification outage recovery, and authenticated audit persistence. |
| Backend unit tests | 69 passed, including outbox backoff, retry limit, safe error recording, assertion replay rejection/fail-closed behavior, RBAC, OIDC verification, data validation, and CI integration-skip enforcement. |
| Frontend `npm test` | 12 passed across 5 files, including command-palette focus and keyboard checks |
| Frontend `npm run build` | TypeScript check and Vite production build succeeded |
| Ruff, Python compile, and `git diff --check` | All checks passed |
| Python security/dependency checks | `pip-audit`: no known third-party vulnerabilities; Bandit `-ll`: no medium/high findings. Internal editable packages are not indexed by PyPI advisory lookup. |
| Frontend dependency check | The last network-enabled `npm audit --audit-level=moderate` reported 0 vulnerabilities. A repeat audit in this work session could not resolve `registry.npmjs.org`; recheck against the live advisory database before release. |
| Docker Compose | All 10 service/frontend images rebuilt and started. Outbox health was checked in six emitting services; each reported `status=ok`, zero pending events, zero dead letters, and no pending age. |
| Location reference import | 113,911 rows; 235 Vietnamese locations; approved `VNSGN` found |
| Local read-only location benchmark | 8,981/8,981 successful over 45 seconds at concurrency 20; 199.28 requests/s, p50 106.2 ms, p95 148.0 ms, p99 163.3 ms |

The benchmark is a smoke measurement from this local Docker environment. It is not a capacity target and does not predict production performance.

## Latest review delta (2026-11-28)

| Check | Result |
|---|---|
| Backend unit tests | 102 passed, including shipment status/risk projection, timestamp validation, DCSA-aligned event shape, and exception-notification routing |
| Shipment integration test | 1 passed against local Compose; verified create/read, role limits, UN/LOCODE rejection, duplicate/conflicting event IDs, outbox/Kafka delivery, and the actor's actual-exception notification |
| Frontend tests and build | 26 passed across 12 files; TypeScript and Vite production build succeeded. Shipment visibility is a lazy-loaded route; the final main JS chunk is 482.97 kB (130.75 kB gzip), below Vite’s 500 kB warning threshold. |
| Ruff, Python compile, and `git diff --check` | Passed |
| Compose runtime | Operation Service, Notification Service, gateway, and frontend were rebuilt/started for the shipment delta test. The full pre-existing integration suite was not rerun in this delta. |
| Browser visual inspection | Not completed: browser access host was unavailable. Build and component tests do not substitute for a direct visual review. |

These checks validate the shipment delta through one cross-service integration scenario. They do not certify the rest of the stack or substitute for production-like load, security, and recovery verification.

## Shipment integration delta (2026-11-29)

| Check | Result |
|---|---|
| Backend unit suite | 109 passed; includes FedEx mapping/OAuth client tests, shipment projection, notification sanitization, and gateway authorization. |
| Shipment integration suite | 4 passed against local Compose; covers shipment creation, customer subject scope and safe notifications, FedEx-disabled behavior, sensor request bounds/timestamp validation, telemetry threshold alerts, idempotency, rotation, and revocation. |
| Frontend | 26 tests passed across 12 files; TypeScript and production Vite build passed. Shipment visibility remains lazy-loaded. |
| Ruff, Python compile, and `git diff --check` | Passed. |
| Compose runtime | Rebuilt the operation service, gateway, frontend, and related dependency images; the local stack is running. |
| Carrier and device source | FedEx behavior was tested with fixtures and disabled-credential route, not against an actual FedEx account. Reefer behavior was tested through synthetic API readings; no real IoT hardware was connected. |
| Browser review | Not completed; the browser access host was unavailable in this session. |

This validates the shipment integration paths in the local demo only. It does not prove automatic live carrier updates, real IdP identity verification, production sensor delivery, predictive ML accuracy, DCSA conformance, performance at scale, penetration resistance, or production readiness.

## Visibility integration follow-up (2026-11-29)

| Check | Result |
|---|---|
| Backend unit suite | 122 passed with `DEBUG=false`; includes FedEx AIV gateway HMAC/byte-preserving relay, payload normalization, shipment ETA projection, weather thresholds/provider failures/horizon, gateway authorization, and callback request-size limits. |
| Frontend | 28 tests passed across 12 files; TypeScript and Vite production build passed. Added direct weather-card attribution, interaction, result, and role-visibility coverage. |
| Static checks | Ruff, Python compileall, and `git diff --check` passed. |
| Integration runtime | Gateway/Operation Service stack rebuilt. Four shipment visibility, customer-scope, reefer, and FedEx-disabled integration scenarios passed against local Compose. The unauthenticated AIV probe returned the expected 503 while no webhook token was configured; the frontend and gateway returned HTTP 200. |
| External providers | Forecast adapter tests use a mocked HTTP transport. No live Open-Meteo/FedEx tenant call was made; AIV subscription/HTTPS callback validation still needs an eligible FedEx account. |
| Manual UI | Not visually reviewed in a browser; component tests, HTTP 200, and a successful production build do not replace a direct visual/accessibility review. |

FedEx's current support documentation says AIV webhooks are offered for U.S.-based billing/shipping accounts; this project has no such account or subscription. DCSA conformance remains a formal scenario-based assessment for a selected standard version and scope. No ML ETA model, real reefer hardware integration, external email/SMS delivery, or direct IdP directory lookup is claimed.

## Verification boundary for this review

The current snapshot has 218 backend tests, 54 frontend tests, a 1,000-request local read-only benchmark, and a local eight-database PostgreSQL restore rehearsal. Shipment-document integration exercised MinIO and ClamAV on the isolated Compose stack. Demo fixture data is now loaded only when `DEMO_MODE=true`; turning that flag off does not remove rows seeded in an earlier run. The Starlette `TestClient`/`httpx` deprecation concern is avoided in the current suite: tests use async HTTPX clients and ASGI transport. The latest npm/Python/Bandit scans found no known third-party advisories or medium/high Bandit findings; local packages are outside PyPI advisory coverage. Docker Scout image scanning was not run because it may transmit private image package/SBOM metadata to an external vulnerability service. OIDC logic and local demo role flows have coverage, but validation against an actual identity provider is outstanding. Independent penetration testing, production-scale load, HA failover and restore on the target environment, and live carrier/e-sign/IoT provider validation remain open gates. VNPT testing additionally needs a registered test tenant. Local recovery excludes MinIO, Kafka, Redis, secrets, and images; define and rehearse coordinated backups for them before production. A green local test suite does not prove production readiness or zero defects.

For a bounded, read-only location search benchmark against a local demo stack, use `scripts/benchmark_locations.py` with an operations-user token in `UDPT_BEARER_TOKEN`. It defaults to 100 requests at concurrency 10, rejects non-local targets unless explicitly allowed, and reports request rate and latency percentiles. Treat the measurements above as a local smoke benchmark, not production capacity evidence.

## Release decision

Do not deploy the checked-in demo configuration with real users or data. Close every gate above against the intended deployment environment, then run the full integration, security, recovery, and load test plan there and get the system owner to approve the operational runbooks.
