# Architecture

Enterprise Business Management System for Logistics ABC — microservices monorepo.

## System context

```
┌─────────────┐     HTTPS      ┌──────────────┐
│  Web Client │ ─────────────► │ API Gateway  │
│  (React)    │                │ JWT + Proxy  │
└─────────────┘                └──────┬───────┘
                                      │
        ┌─────────────────────────────┼─────────────────────────────┐
        ▼                             ▼                             ▼
  Contract (8001)              Workflow (8005)               Billing (8004)
  Pricing (8002)               Notification (8006)           Operation (8003)
                               Audit (8007)                  E-Sign (8008)
        │                             │                             │
        └──────────────┬──────────────┴──────────────┬──────────────┘
                       ▼                             ▼
                 PostgreSQL                      Kafka + Redis
              (database-per-service)     (events, idempotency, rate limit)
```

## Design principles

| Principle | Implementation |
|-----------|----------------|
| **Database per service** | 8 PostgreSQL databases with per-service login roles — see `infra/k8s/base/postgres/bootstrap-databases.sh` |
| **No cross-DB joins** | Logical UUID links; sync via REST or Kafka events |
| **Config-driven workflow** | No hard-coded approval if/else — `config/workflow_definitions.json` |
| **State machines** | `udpt_common.StateMachine` + `config/state_machines.json` |
| **Route-level frontend loading** | Page modules load on navigation behind a shared `Suspense` fallback; the application shell stays in the initial bundle. |
| **Thin controllers** | Routes → Services → Repositories |
| **Transactional outbox** | Workflow domain and business audit events are written to the emitting service's `outbox_events` in the same local DB transaction. The long-lived Kafka producer requests `acks=all` and enables producer idempotence; Audit and Notification consumers deduplicate by stable event ID. This is not end-to-end exactly-once processing. |
| **Retry and repair** | Failed Kafka publishes use persisted exponential backoff (2 seconds to 1 hour), up to 30 attempts, then remain in outbox `DEAD_LETTER` until an operator explicitly replays them. Consumers retry a handler up to three times, then publish the original record to `udpt.domain.events.dlq` before committing its source offset. `/health/outbox`, consumer health metrics, and `scripts/replay_outbox_event.py` / `scripts/replay_consumer_dlq.py` support inspection and repair. |
| **Async side effects** | Shipment domain events are persisted in the operation outbox and relayed to Kafka; actual shipment exceptions → Notification; audit records → Kafka → Audit; workflow events → Kafka → Notification / Audit; expiry reminders use a separate internal HTTP call |
| **API versioning** | All REST under `/api/v1` |
| **Security** | JWT and per-method RBAC at gateway; short-lived HMAC assertions with one-time Redis-backed nonces for forwarded users and internal services; assignee user id in workflow (APR-01) |
| **Request tracing** | The gateway validates or creates an RFC 4122 `X-Request-ID`, returns it to the caller, forwards it to the domain service, and includes it in request completion logs. Signed service calls propagate the same diagnostic ID; it is not an authentication credential. |
| **Gateway connections** | Gateway-to-service HTTP requests share a bounded keep-alive connection pool with explicit connect and pool timeouts; webhook requests use shorter per-request timeouts. |
| **DLQ visibility** | The observability probe reads Kafka metadata and reports retained records in the consumer DLQ topic. This is durable broker state, but it is not an unresolved-message count because replay preserves the original DLQ record. |
| **Request idempotency** | Mutating requests that supply `X-Idempotency-Key` are cached in Redis for 24 hours, scoped by user/service/path and checked against method, path, query, and body fingerprint. Replays preserve response bytes and bodyless HTTP statuses. This is best-effort gateway replay protection, separate from consumer event deduplication: Redis loss or a cache-write failure after a downstream commit can leave a retry ambiguous, so it is not an exactly-once guarantee. |
| **Expiry alerts** | Background scheduler in contract-service (contracts + price lists within 30 days) |

To inspect a consumer DLQ entry without changing Kafka, run `docker compose exec audit-service python /app/scripts/replay_consumer_dlq.py <dead_letter_id>`. After correcting the consumer failure, append `--apply` to republish that event to the domain topic. Replay refuses events without a bounded event ID because consumers need it for deduplication. The command does not delete the original DLQ record; repeated replay is possible and consumers must continue deduplicating by event ID.

## Request flow

1. Client calls Gateway with `Authorization: Bearer <JWT>`.
2. Gateway validates or creates a request ID, validates the token and per-method role policy, applies the rate limit, and forwards the user identity with a short-lived HMAC signature and diagnostic request ID.
3. Service executes domain logic, persists to its DB.
4. Domain and audit events are enqueued to the local **outbox** in the same transaction as the business change → a long-lived relay publishes them to Kafka. The relay requests all in-sync replica acknowledgements and enables Kafka producer idempotence for retries in the producer session.
5. Notification and Audit consume events independently. Each handler commits its database work before committing the Kafka offset; a crash between those commits can cause redelivery, which the consumers handle with the unique source event ID. A handler is retried three times; persistent failures are sent to a consumer DLQ before the source offset is committed. If the DLQ write succeeds but the offset commit fails, a duplicate DLQ record is possible. Publish retries are bounded at 30 attempts; both DLQs require reviewed operator replay. Expiry reminders use the internal HTTP notification route.

### Workflow status delivery

An approval decision and its `workflow_status_deliveries` row are committed in the **same workflow-service PostgreSQL transaction**. A background relay claims due rows with `FOR UPDATE SKIP LOCKED`, records a 45-second lease, and calls the owning document service using signed internal REST. The owner service is responsible for its own local transaction. A successful response marks the delivery `DELIVERED`; transient failures use persisted exponential backoff from 2 seconds up to 1 hour, with at most 12 attempts. Exhausted work stays in `DEAD_LETTER`; an Admin can inspect it and request an audited replay. The relay's lease/attempt check prevents an expired worker from overwriting a newer worker's result.

This is **at-least-once forward recovery**, not exactly-once delivery and not a general Saga with compensating business commands. If the owner commits but its response is lost, the callback can be sent again; owner handlers tolerate repeating the same outcome. A workflow decision is authoritative as soon as the workflow transaction commits, so the owning document may briefly show its prior status. The workflow service exposes callback queue depth/age and dead letters through `/health/outbox`; the Event Observatory surfaces those metrics. Replay and callback behavior still need a live-stack regression run after deployment.

An Admin can review callback deliveries at `GET /api/v1/workflows/outbox/status-deliveries`; only a dead-letter item can be replayed using `POST /api/v1/workflows/outbox/status-deliveries/{id}/replay`. Director/Admin can inspect queue state, while replay requires Admin. The replay action is added to the same workflow database's audit outbox.

Request IDs are validated UUIDs; malformed caller values are replaced with a new UUID. The ID is for log correlation only and is not used for authorization or deduplication. Gateway and service completion logs include method, path, status, duration, and request ID, without query strings or request bodies.

## Shipment visibility

Shipment planning and event records live in the Operation Service's own database. `POST /api/v1/operations/shipments` creates a shipment; `POST /api/v1/operations/shipments/{id}/events` appends a normalized event. The event record keeps DCSA 2.2-style event type, classifier (`ACT`/`PLN`/`EST`), code, event time, and UN/LOCODE apart from an internal milestone used to project operational status. A provider event ID is unique per source and replaying the same event is idempotent; reusing that ID with different data returns a conflict.

Shipment writes enqueue `SHIPMENT_CREATED` and `SHIPMENT_EVENT_RECORDED` to the same local transactional outbox. Notification Service creates deduplicated operator exception alerts and customer-safe in-app milestone updates. An administrator can map a shipment to an OIDC subject only after recording an out-of-band verification reference; that mapping is audit logged and returned only by an Admin-only access endpoint. Customer routes scope every lookup to the signed-in subject and return sanitized actual milestones, not internal event descriptions or actor metadata. Email/SMS delivery is not configured.

### Customer portal identity and quote intake

Contract Service owns `customer_portal_accounts`, which maps an opaque OIDC `sub` to one active customer-master record. An Admin creates or revokes a link after the organization's own out-of-band identity check and records the verification reference; all changes are audited, and an active subject is unique across customer records. This is an administrative attestation workflow, not a direct query or proof from the IdP.

Before Operations accepts a new quote request, it sends the authenticated subject to Contract Service over short-lived HMAC-signed internal HTTP. Contract Service returns only the active customer ID, code, name, and status. Operations fails closed if the subject is unlinked, the customer is suspended, or the dependency is unavailable; it snapshots the master customer ID/name on the request. No cross-database foreign key is used. Earlier free-text requests remain visible and marked unverified rather than being guessed into a customer account. Quote intake still does not calculate a rate, reserve capacity, or book a carrier.

The operation service has a FedEx Basic Integrated Visibility adapter for operator-triggered snapshots and a separate Advanced Integrated Visibility callback at the gateway. The public callback validates the HMAC signature on the raw body, then relays through signed internal service authentication. The operation service processes `scanEvent`, `previousEvents`, and ETA updates as normalized immutable records with provider-event deduplication; it does not retain raw payloads, recipient details, or POD media. The signature and payload mapping have local fixture tests, but there is no FedEx tenant configured to run FedEx's own callback test or verify licensed production delivery. SLA risk remains a deterministic rule based on the most recently observed ETA and planned delivery, not an ML prediction.

An Operations, Director, or Admin user can request destination-point weather context from Open-Meteo for the ETA/planned arrival hour. This forecast uses the destination coordinates only, returns a separate threshold-based weather indicator, and does not change ETA or SLA risk. Requests are on demand, with a 16-day horizon and no persisted forecast cache; no route-wide disruption model or weather-driven ETA model is claimed.

Administrators can provision a reefer device with a random bearer token stored as a hash, rotate the token, or revoke the device. Rotation invalidates the previous token; revocation prevents further readings. The gateway limits and forwards telemetry through a signed service assertion; readings are idempotent per device event ID, constrained by timestamp and physical range, and create an equipment exception when outside the configured cargo range. The UI can show the recent temperature trend and device last-seen state. This is a device ingestion interface, not a connected sensor, device fleet manager, or validated cold-chain control. Configure HTTPS at the ingress before devices send credentials. External email/SMS delivery and validation with an actual sensor and cargo-specific SOP remain future work.

The DCSA announcement dated 30 September 2026 says Track & Trace 3.0.0 adds IoT and reefer event types, initially for members and partners, with public availability planned for the second half of 2027. This project stores DCSA-aligned event fields and a separate internal sensor model; it has not passed DCSA conformance and does not claim full 2.2 or 3.0 compliance. See the [DCSA Track & Trace implementation guide](https://reference.dcsa.org/content/standards/guidelines/implementation-guides/implementing-track-and-trace) and [DCSA 3.0 release announcement](https://dcsa.org/newsroom/track-and-trace-3-0-0-iot-reefer-visibility).

## Distributed guarantees and limits

- Database transactions are local to each service. Workflow creation still uses signed synchronous REST from the owner to the Workflow Service. Final/rejected/revision document-status callbacks use the durable PostgreSQL delivery queue above; owner updates are eventually consistent. There is no general Saga coordinator, cross-service atomic commit, or business compensation command. A timed-out owner call may be repeated, so duplicate same-outcome handling remains required.
- Audit records and workflow domain events use per-service transactional outboxes. Acknowledged events can still be duplicated across the database/Kafka commit boundary or producer restarts, so Audit and Notification enforce idempotency with unique event IDs. The relay retries up to 30 times and then requires manual replay; the course deployment has one Kafka broker, so `acks=all` does not provide broker-failure tolerance. Do not describe this as exactly-once or unconditional delivery. Other cross-service business changes still use synchronous service calls.
- Shipment and customer notification writes use the operation outbox and event-level deduplication. The optional FedEx connector is an on-demand Basic Integrated Visibility API call; without approved FedEx credentials it remains disabled. No carrier push webhook, scheduled poller, ETA model, or conformance sandbox is configured. Adding a carrier name does not connect that carrier.
- The producer sets a Kafka key from the aggregate/entity identifier to route related events to the same partition. This supports partition-local ordering, but the application does not guarantee strict ordering if multiple relay instances race or work is replayed; the demonstrated topology runs one replica per service.
- Schema startup uses a version ledger plus ordered per-service SQL migrations. The first baseline creates missing model tables; future column/index changes belong in numbered migration files. Migrations are forward-only and still require environment-specific backup/rollback rehearsal.
- Kafka, PostgreSQL, and Redis each run as a single demo instance, and app deployments use one replica. This demonstrates service boundaries and failure handling, but does not provide broker/database HA or production horizontal scaling.
- The Director/Admin Event Observatory aggregates HTTP liveness checks, direct Redis PING, Kafka protocol/metadata access, per-service transactional outbox counts, approximate Audit/Notification consumer lag, and retained Kafka consumer-DLQ records. The consumer's own processed and DLQ counters remain in-memory since process start; retained Kafka records include replayed history and are not an unresolved backlog measure. Request IDs correlate application logs, but there are no distributed trace spans, broker replication/ISR metrics, broad service metrics, or external alerting. HTTP liveness checks are not full dependency-readiness checks.

## Service boundaries

See **[docs/SERVICE_MAP.md](./SERVICE_MAP.md)** for the team navigation index.

## Related documents

- [Team assignment](./TEAM_ASSIGNMENT.md)
- [Service map](./SERVICE_MAP.md)
- [Assignment spec](./QTKD_DATH.pdf)
- [Sample data](./Data%20sample.pdf)
