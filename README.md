# Logistics ABC — Distributed Operations Platform

A coursework-scale logistics platform that connects customer and contract setup, approvals, shipment operations, service pricing, billing, notifications, and audit history in one role-aware web application.

> **Status:** built for the Distributed Applications course and local evaluation. It is not certified or ready for production use with real customer, contract, shipment, or payment data. See [Production Readiness](docs/PRODUCTION_READINESS.md).

## Product tour

**In one sentence:** this app follows a freight agreement from customer setup and approval through shipment activity and billing, while giving each team a role-specific workspace.

Sales creates the customer and agreement. A separate Sales Staff reviewer, Sales Manager, Legal, Accounting, and Director review the configured approval steps. Operations records shipment milestones and service quantities. Accounting checks quantities against effective-dated prices and prepares a statement. Customers see only shipments mapped to their account; Admins inspect audit history and event delivery.

The screenshots below were captured from the local demo on **29 November 2026**. They use fictional course records. Shipment events are entered by Operations in this demo; they are not live GPS or carrier updates. The Customer screenshot shows the real empty state for `customer01`: no shipment is currently mapped to that demo identity. This is documented rather than filled with a misleading screenshot fixture.

![Logistics ABC sign-in page with demo-role shortcuts](docs/screenshots/login-hero.jpg)

<details>
<summary><strong>Sales — freight workspace and agreement-to-billing overview</strong></summary>

![Sales workspace dashboard with customer setup, approvals, rates, and billing flow](docs/screenshots/sales-workspace.jpg)

</details>

---

<details>
<summary><strong>Sales reviewer — assigned approval inbox</strong></summary>

![Sales reviewer inbox with one assigned agreement and approve, request-revision, and reject actions](docs/screenshots/approval-inbox.jpg)

</details>

---

<details>
<summary><strong>Operations — shipment visibility workspace</strong></summary>

![Operations shipment visibility dashboard, including synthetic sample counts and clear carrier-data limitations](docs/screenshots/operations-dashboard.jpg)

</details>

---

<details>
<summary><strong>Accounting — billing statement review</strong></summary>

![Accounting billing list with a demo payment statement, amount, lifecycle state, and available actions](docs/screenshots/accounting-billing.jpg)

</details>

---

<details>
<summary><strong>Customer — account-scoped shipment portal</strong></summary>

![Customer shipment portal empty state for an account with no currently mapped shipments](docs/screenshots/customer-portal-empty.jpg)

</details>

---

<details>
<summary><strong>Admin — audit trail</strong></summary>

![Admin audit trail showing synthetic contract and shipment changes with actor and timestamp](docs/screenshots/admin-audit-trail.jpg)

</details>

---

## What each role does

| Role | Typical work |
|---|---|
| Sales staff | Maintain customer records, create freight agreements, submit them, or review a contract assigned to a different Sales Staff user |
| Legal | Review assigned agreement terms and request changes or approve |
| Sales manager | Review assigned commercial approvals |
| Director | Complete the final approval stage and view executive-level work |
| Operations | Record shipment milestones, service quantities, and reefer readings in the demo |
| Accounting | Reconcile contract prices and recorded activity into billing statements |
| Customer | Search shipments associated with the customer account and view safe status updates |
| Admin | Review event-delivery health and manage permitted dead-letter replay actions |

Access is enforced by role and customer subject mapping. A role only sees the routes and records authorized for that identity; the UI is not the authorization boundary.

## End-to-end business flow

```mermaid
flowchart LR
  accTitle: Freight agreement to customer billing
  accDescr: Sales creates a freight agreement, five assigned roles review it in sequence, Operations records activity, and Accounting prepares a bill. Revision and rejection paths are explicit.
  sales_user[Sales submitter] --> agreement[Customer and freight agreement]
  agreement --> submit[Submit for approval]
  submit --> reviewer[Independent Sales Staff reviewer]
  reviewer --> manager[Sales Manager]
  manager --> legal[Legal]
  legal --> accounting_review[Accounting review]
  accounting_review --> director[Director]
  reviewer -. request revision .-> sales_revision[Sales updates and resubmits]
  manager -. request revision .-> sales_revision
  legal -. request revision .-> sales_revision
  accounting_review -. request revision .-> sales_revision
  director -. request revision .-> sales_revision
  sales_revision --> submit
  reviewer -. reject .-> rejected[Rejected agreement]
  manager -. reject .-> rejected
  legal -. reject .-> rejected
  accounting_review -. reject .-> rejected
  director -. reject .-> rejected
  director --> approved[Approved agreement]
  approved --> ops[Operations records shipment events and service quantities]
  approved --> pricing[Pricing supplies contract-linked effective rate]
  ops --> billing[Billing reconciles quantities and snapshots charges]
  pricing --> billing
  billing --> statement[Accounting reviews and issues statement]
  ops -. shipment domain events .-> kafka[Kafka event topic]
  kafka --> notify[Notification and audit consumers]
  notify --> customer[Customer sees mapped, customer-safe shipment updates]
```

The approval order is loaded from [`config/workflow_definitions.json`](config/workflow_definitions.json). A revision returns the document to Sales for correction and resubmission; rejection ends that approval attempt. Workflow decisions are committed before their signed callback updates the owning document service, so the document status can be briefly eventually consistent.

## Runtime architecture

The repository is a monorepo: a React/TypeScript client calls a FastAPI API Gateway, which enforces JWT, role policy, rate limits, and idempotency before routing to eight independently runnable services. Each service owns its logical PostgreSQL database and business rules. Local Compose runs one PostgreSQL process containing those separate databases; it is not a highly available database cluster.

```mermaid
flowchart LR
  accTitle: Logistics ABC local runtime architecture
  accDescr: Role-scoped browser requests go through the API Gateway to eight services with separate logical databases. Selected services publish outbox events to Kafka; Audit and Notification consume them. Redis and RustFS provide supporting infrastructure.
  roles[Sales, Legal, Operations, Accounting, Customer, Admin] --> browser[React and TypeScript web app]
  browser -->|HTTPS or local HTTP demo| gateway[FastAPI API Gateway<br/>JWT, RBAC, rate limit, idempotency]
  gateway --> contract_service[Contract Service]
  gateway --> pricing_service[Pricing Service]
  gateway --> operation_service[Operation Service]
  gateway --> billing_service[Billing Service]
  gateway --> workflow_service[Workflow Service]
  gateway --> notification_service[Notification Service]
  gateway --> audit_service[Audit Service]
  gateway --> esign_service[E-Sign Service<br/>simulated provider in demo]
  contract_service --> service_databases[(Eight service-owned logical databases<br/>one PostgreSQL instance in local Compose)]
  pricing_service --> service_databases
  operation_service --> service_databases
  billing_service --> service_databases
  workflow_service --> service_databases
  notification_service --> service_databases
  audit_service --> service_databases
  esign_service --> service_databases
  contract_service -->|attachments| object_store[RustFS S3-compatible object storage]
  gateway -->|limits, replay keys, signed assertion nonces| redis[Redis]
  operation_service -->|optional connector; no demo credentials| carrier[Carrier API boundary]
  contract_service --> event_services[Participating services<br/>local transactional outbox and relay]
  pricing_service --> event_services
  operation_service --> event_services
  billing_service --> event_services
  workflow_service --> event_services
  esign_service --> event_services
  event_services --> kafka[Kafka<br/>udpt.domain.events]
  kafka --> audit_service
  kafka --> notification_service
```

The database node in the diagram represents **separate logical databases and service credentials**, not shared tables or cross-service joins. Local Compose uses a single PostgreSQL instance and a single Kafka broker. E-Sign uses a simulated provider in demo mode; carrier calls are disabled without provider credentials.

| Component | Responsibility |
|---|---|
| API Gateway | JWT/OIDC validation, role checks, request limits, idempotency, internal routing, and health/observability endpoints |
| Contract Service | Customer records, freight agreements, attachments, and contract lifecycle |
| Pricing Service | Service catalog and effective-dated price lists |
| Operation Service | Shipment events, service quantities, location validation, and demo reefer telemetry |
| Billing Service | Period statements and immutable price snapshots |
| Workflow Service | Configurable approvals and durable retry for the document-status callback path |
| Notification Service | User-facing notifications |
| Audit Service | Append-only audit records |
| E-Sign Service | Provider boundary with a simulated local demo provider |
| PostgreSQL | Separate logical database and service credentials for each domain service |
| Kafka | Asynchronous event fan-out for audit and notifications |
| Redis | Gateway rate limiting, idempotency, and short-lived internal assertion replay protection |
| RustFS | S3-compatible contract attachment storage |

### Distributed-systems concepts demonstrated

- Service-owned persistence and bounded-context APIs
- Synchronous REST for request/response work and Kafka for asynchronous event delivery
- Transactional outbox, event IDs, consumer deduplication, bounded retries, and dead-letter handling
- Role-aware API gateway and signed internal service assertions
- Durable, at-least-once workflow callback delivery with retry and dead-letter state

| Course concept | Where it appears | What the demo does not claim |
|---|---|---|
| Service boundaries and database-per-service | Eight domain services with separate logical PostgreSQL databases and credentials | No cross-service transaction or cross-database join |
| Synchronous vs asynchronous communication | REST for request/response and internal calls; Kafka for event fan-out | Kafka is not used as a universal replacement for REST |
| Transactional outbox | A domain change and its event row commit in one service-local transaction | A single Kafka broker does not provide HA; publish/consume can be repeated |
| Idempotency and deduplication | Gateway request-key fingerprinting; consumer dedup by stable event ID | Request idempotency and event deduplication solve different replay problems |
| Eventual consistency | Workflow callback queue updates the owning document after workflow decision commits | A briefly stale owner document is possible while callback delivery is pending |
| Retry and dead-letter recovery | Bounded outbox retry, consumer retry, retained Kafka DLQ, audited callback replay | No general Saga coordinator or compensating business transaction |
| Identity and authorization | JWT, gateway method/resource RBAC, signed internal assertions, customer subject mapping | A UI route is not an authorization boundary; demo credentials are not production credentials |

### Transactional outbox, Kafka, and consumer recovery

```mermaid
sequenceDiagram
  accTitle: Durable shipment event delivery
  accDescr: The Operations service commits the shipment change and outbox event in one local transaction. A relay publishes to Kafka, and Notification deduplicates before committing its Kafka offset. Retries and DLQ are at least once, not exactly once.
  actor ops_user as Operations user
  participant gateway as API Gateway
  participant ops as Operations service
  participant op_db as Operation database
  participant relay as Outbox relay
  participant kafka as Kafka
  participant notify as Notification consumer
  participant notify_db as Notification database
  ops_user->>gateway: Record shipment event
  gateway->>ops: Authorized request with signed identity
  ops->>op_db: BEGIN: update shipment and insert outbox row
  op_db-->>ops: COMMIT
  ops-->>gateway: Event recorded
  gateway-->>ops_user: Success response
  loop Poll due outbox rows with bounded retry
    relay->>op_db: Claim row and lease
    relay->>kafka: Publish event_id and shipment key (acks=all)
    kafka-->>relay: Broker acknowledgement
    relay->>op_db: Mark row published
  end
  kafka-->>notify: Deliver event (at least once)
  notify->>notify_db: Deduplicate event_id and persist notification
  notify->>kafka: Commit source offset after database commit
  alt Handler keeps failing
    loop Retry handler up to three times
      notify->>notify_db: Retry idempotent processing
    end
    notify->>kafka: Publish original event to consumer DLQ
    notify->>kafka: Commit source offset after DLQ write
  end
```

If a consumer commits its database work and crashes before committing the Kafka offset, Kafka can deliver that event again; the stable event ID and consumer uniqueness check make repeated processing safe. If the DLQ write succeeds but committing the source offset fails, duplicate DLQ records are possible. The guarantee is **at-least-once with idempotent consumers**, not exactly-once.

These patterns do **not** provide exactly-once processing. The demo has a single Kafka broker and a single PostgreSQL instance. The callback retry flow is scoped forward recovery, not a general Saga coordinator with compensating transactions. More detail is in [Architecture](docs/ARCHITECTURE.md) and [Service Map](docs/SERVICE_MAP.md).

## Run locally

### Requirements

- Docker Desktop with Docker Compose v2
- Git
- Optional for running tests on the host: Python 3.11+ and Node.js 24+

### Start the full demo

From the repository root:

```sh
cp .env.example .env
make up
```

The first start builds the images and initializes the local databases, Kafka topics, and demo data. Allow a few minutes for health checks to pass.

| Entry point | URL |
|---|---|
| Web application | [http://localhost:5173](http://localhost:5173) |
| API Gateway health | [http://localhost:8080/health](http://localhost:8080/health) |
| API documentation | [http://localhost:8080/docs](http://localhost:8080/docs) |
| RustFS console | [http://localhost:9001](http://localhost:9001) |

Useful commands:

```sh
make ps       # service status
make logs     # follow all service logs
make down     # stop containers and keep local data
make clean    # stop containers and delete Compose volumes
```

`make clean` permanently deletes the local demo database, Kafka, Redis, and object-storage volumes.

### Demo sign-in

With the default `DEMO_MODE=true` local configuration, the demo password is the same as the username. These credentials are fixtures, not secure passwords; demo authentication is rejected when demo mode is disabled.

| Username | Role |
|---|---|
| `sale01` | Sales staff |
| `legal01` | Legal |
| `manager01` | Sales manager |
| `director01` | Director |
| `ops01` | Operations |
| `account01` | Accounting |
| `customer01` | Customer portal |
| `admin01` | Admin |

The login page also offers role shortcuts in demo mode. Use them only on a trusted local demo instance. For OIDC setup, see [Identity Provider Integration](docs/INTEGRATIONS/IDENTITY_PROVIDER.md).

## Verify changes

The current local verification snapshot was recorded on **29 November 2026**:

| Check | Result |
|---|---|
| Backend unit tests | 153 passed |
| Backend integration tests on a fresh isolated Compose stack | 18 passed |
| Frontend tests | 46 passed across 18 test files |
| Frontend production build | Passed |
| Ruff lint and format checks | Passed; 288 Python files formatted |
| Python compile check | Passed |
| Docker Compose and Kubernetes Kustomize rendering | Passed |
| Browser screenshots | Sign-in, Sales workspace, approval inbox, Operations dashboard, Accounting billing, Customer portal, and Admin audit captured from the running local demo; Customer portal currently has no shipment mapped to `customer01` |

Re-run the focused suites with:

```sh
# Frontend
cd frontend
npm ci
npm test
npm run build
cd ..

# Backend unit tests (after installing project test dependencies)
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[test]" -e backend/libs/udpt_common
env -u DEBUG pytest backend/tests/unit -q
```

The live-stack integration suite requires Docker and a clean isolated test stack. See the [integration test fixtures](backend/tests/fixtures/README.md) and [CI workflow](.github/workflows/ci.yml) for the project’s checks.

## Demo data

- Business records in `config/seed_data.json` are fictional course fixtures: customers, agreements, prices, volumes, and bills are not real transactions.
- Location reference data is based on UN/LOCODE release 2025-1 and is transformed for this app. Dataset-specific redistribution terms are **not confirmed**; review [data provenance and reuse notes](data/README.md) before sharing or using the dataset outside the course project.
- The app’s ETA risk indicator is a deterministic deadline rule. It is not an AI prediction, weather forecast, or live carrier service.

Read the plain-language [Demo Data Guide](data/DEMO_DATA_GUIDE.md).

## Known limits before real-world use

This project is a demonstrator, not a production logistics platform. Among the remaining deployment gates:

- No high-availability or multi-region setup; local Compose uses single PostgreSQL, Kafka, Redis, and object-storage instances.
- E-signature is simulated by default. The VNPT adapter has not been validated against a registered test tenant.
- No carrier tenant or production webhook has been configured. Shipment records use demo events unless a provider is explicitly configured and verified.
- Reefer telemetry accepts API readings; no physical IoT device is connected.
- No independent penetration test, production-scale load test, or real disaster-recovery rehearsal has been completed.
- Identity-provider behavior, operational monitoring, secret rotation, retention, and recovery objectives must be validated in the target environment.

The full gate list and evidence are maintained in [Production Readiness](docs/PRODUCTION_READINESS.md). Do not use the demo configuration with real customer or billing data.

## Project documentation

| Document | Purpose |
|---|---|
| [Defense Guide](docs/DEFENSE_GUIDE.md) | Suggested course presentation and distributed-systems discussion |
| [Architecture](docs/ARCHITECTURE.md) | Service boundaries, data ownership, and communication patterns |
| [Service Map](docs/SERVICE_MAP.md) | Service and use-case mapping |
| [Production Readiness](docs/PRODUCTION_READINESS.md) | Evidence, limitations, and deployment gates |
| [Backup and Restore](docs/POSTGRES_BACKUP_RESTORE.md) | PostgreSQL operational runbook |
| [Integrations](docs/INTEGRATIONS/) | Identity, carrier, shipment visibility, and e-sign boundaries |
| [Data Guide](data/README.md) | Data source, provenance, transformation, and reuse notice |
| [Contribution Guide](CONTRIBUTING.md) | Local development conventions |
| [Security Policy](SECURITY.md) | Responsible vulnerability reporting |

## Repository map

```text
backend/
  gateway/                 API Gateway, authentication, RBAC, proxy, observability
  services/                Contract, Pricing, Operation, Billing, Workflow,
                           Notification, Audit, and E-Sign services
  libs/udpt_common/        Shared Python utilities
  tests/                   Unit and live-stack integration tests
frontend/
  src/api/                 Typed API clients grouped by domain
  src/components/          Shared layout and accessible UI components
  src/pages/               Role workflows and route-level pages
  src/context/             Authentication and shared app state
config/                    Demo data, state machines, and workflow definitions
data/                      Reference dataset, provenance, and plain-language guide
docker-compose.yml         Local multi-service demo stack
infra/k8s/                 Kubernetes base manifests and course overlay
design-system/             Shared visual tokens and design guidance
scripts/                   Data, backup, restore, outbox, and DLQ operations
docs/
  screenshots/             README screenshots from the local demo
  INTEGRATIONS/             Identity, carrier, shipment, and e-sign boundaries
  *.md                     Architecture, operations, and course materials
```

Start with [`docs/SERVICE_MAP.md`](docs/SERVICE_MAP.md) to find a use case's service, route, database, and frontend page. Each backend service follows the same broad layering convention: API routes → domain service logic → repository/database, with Pydantic schemas at request boundaries.

## License

The application code is provided under the [MIT License](LICENSE). The repository-level license does not grant additional rights to third-party data; see [data/README.md](data/README.md) for the UN/LOCODE notice.
