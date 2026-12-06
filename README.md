# Logistics ABC — Distributed Operations Platform

A coursework-scale logistics platform that connects customer and contract setup, approvals, shipment operations, service pricing, billing, notifications, and audit history in one role-aware web application.

> **Status:** built for the Distributed Applications course and local evaluation. It is not certified or ready for production use with real customer, contract, shipment, or payment data. See [Production Readiness](docs/PRODUCTION_READINESS.md).

## Contents

- [Product tour](#product-tour)
  - [Screenshots by role](#screenshots-by-role)
  - [What each role does](#what-each-role-does)
- [End-to-end business flow](#end-to-end-business-flow)
- [Runtime architecture](#runtime-architecture)
  - [Distributed-systems concepts](#distributed-systems-concepts-demonstrated)
  - [Transactional outbox, Kafka, and consumer recovery](#transactional-outbox-kafka-and-consumer-recovery)
- [Run locally](#run-locally)
- [Verify changes](#verify-changes)
- [Demo data](#demo-data)
- [Customer shipment portal](docs/SHIPMENT_CUSTOMER_PORTAL.md)
- [Shipment document operations](docs/SHIPMENT_DOCUMENT_OPERATIONS.md)
- [Known limits before real-world use](#known-limits-before-real-world-use)
- [Project documentation](#project-documentation)
- [Repository map](#repository-map)
- [License](#license)

## Product tour

**In one sentence:** this app follows freight agreements from customer setup and approval through shipment activity and billing, with public tracking, customer shipment self-service, and a Sales-reviewed quote-request intake.

Sales creates the customer and agreement. A separate Sales Staff reviewer, Sales Manager, Legal, Accounting, and Director review the configured approval steps. Operations records shipment milestones and service quantities. Accounting checks quantities against effective-dated prices and prepares a statement. Customers see only shipments mapped to their account; Admins inspect audit history and event delivery.

The screenshots below were captured from the local demo on **29 November 2026**. They use fictional course records and predate the public tracking, document, claim, customer preference, and quote-request updates documented below. Shipment events are entered by Operations in this demo; they are not live GPS or carrier updates. Click any thumbnail to open its full-size capture.

### Screenshots by role

<table>
  <caption>Role-specific product screens. Select a thumbnail to open the full-size screenshot.</caption>
  <tbody>
    <tr>
      <td align="center" valign="top"><a href="docs/screenshots/login-hero.jpg"><img src="docs/screenshots/login-hero.jpg" width="220" alt="Logistics ABC sign-in page with demo-role shortcuts"></a><br><strong>Sign in</strong><br><sub>Initial entry page and demo roles</sub></td>
      <td align="center" valign="top"><a href="docs/screenshots/sales-workspace.jpg"><img src="docs/screenshots/sales-workspace.jpg" width="220" alt="Sales workspace dashboard showing the freight agreement-to-billing overview"></a><br><strong>Sales</strong><br><sub>Customer setup and commercial work</sub></td>
    </tr>
    <tr>
      <td align="center" valign="top"><a href="docs/screenshots/approval-inbox.jpg"><img src="docs/screenshots/approval-inbox.jpg" width="220" alt="Sales reviewer inbox with one assigned agreement and approval actions"></a><br><strong>Sales reviewer</strong><br><sub>Approve, request revision, or reject</sub></td>
      <td align="center" valign="top"><a href="docs/screenshots/operations-dashboard.jpg"><img src="docs/screenshots/operations-dashboard.jpg" width="220" alt="Operations shipment visibility dashboard with synthetic counts and carrier-data limitations"></a><br><strong>Operations</strong><br><sub>Shipment and service activity</sub></td>
    </tr>
    <tr>
      <td align="center" valign="top"><a href="docs/screenshots/accounting-billing.jpg"><img src="docs/screenshots/accounting-billing.jpg" width="220" alt="Accounting billing list showing a demo payment statement and lifecycle actions"></a><br><strong>Accounting</strong><br><sub>Review and reconcile a statement</sub></td>
      <td align="center" valign="top"><a href="docs/screenshots/customer-shipments.jpg"><img src="docs/screenshots/customer-shipments.jpg" width="220" alt="Customer portal showing two synthetic shipments mapped to the demo account"></a><br><strong>Customer</strong><br><sub>Account-scoped shipment visibility · <a href="docs/screenshots/customer-portal-empty.jpg">empty state</a></sub></td>
    </tr>
    <tr>
      <td align="center" valign="top"><a href="docs/screenshots/customer-portal-empty.jpg"><img src="docs/screenshots/customer-portal-empty.jpg" width="220" alt="Customer portal showing the empty state before shipments are mapped to the demo account"></a><br><strong>Customer · empty state</strong><br><sub>Before an authorized shipment mapping</sub></td>
      <td align="center" valign="top"><a href="docs/screenshots/admin-audit-trail.jpg"><img src="docs/screenshots/admin-audit-trail.jpg" width="220" alt="Admin audit trail showing synthetic contract and shipment changes"></a><br><strong>Admin</strong><br><sub>Trace changes by actor and time</sub></td>
    </tr>
  </tbody>
</table>

The populated Customer screenshot is a synthetic local-demo capture showing two shipments mapped to `customer01`; the linked empty-state capture shows what a fresh account sees before an authorized mapping is made. These are separate demo snapshots, so the populated screenshot does not imply that a new local database is preloaded with those assignments. All shipment records and carrier labels shown in this README are fictional course data; no carrier or GPS feed is connected.

## What each role does

| Role | Typical work |
|---|---|
| Sales staff | Maintain customer records, create freight agreements, respond to quote requests, submit agreements, or review a contract assigned to a different Sales Staff user |
| Legal | Review assigned agreement terms and request changes or approve |
| Sales manager | Review assigned commercial approvals and the quote-request queue |
| Director | Complete the final approval stage and view executive-level work |
| Operations | Record shipment milestones, service quantities, and reefer readings in the demo |
| Accounting | Reconcile contract prices and recorded activity into billing statements |
| Customer | Request freight follow-up, search assigned shipments, download shared PDFs, submit a shipment issue, manage in-app shipment alerts, and export an account-scoped CSV report |
| Admin | Review event-delivery health, manage permitted dead-letter replay actions, and link or revoke verified customer-portal identities |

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
  accDescr: Role-scoped browser requests go through the API Gateway to eight domain services. Each service connects to its own named database inside the local PostgreSQL process. Selected services relay transactional outbox events to Kafka for Audit and Notification consumers. Redis, RustFS, and optional external providers are supporting components.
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
  subgraph local_postgres[One PostgreSQL process in local Compose]
    direction TB
    contract_db[(contract_db)]
    pricing_db[(pricing_db)]
    operation_db[(operation_db)]
    billing_db[(billing_db)]
    workflow_db[(workflow_db)]
    notification_db[(notification_db)]
    audit_db[(audit_db)]
    esign_db[(esign_db)]
  end
  contract_service --> contract_db
  pricing_service --> pricing_db
  operation_service --> operation_db
  billing_service --> billing_db
  workflow_service --> workflow_db
  notification_service --> notification_db
  audit_service --> audit_db
  esign_service --> esign_db
  contract_service -->|attachments| object_store[RustFS S3-compatible object storage]
  gateway -->|limits, replay keys, signed assertion nonces| redis[Redis]
  operation_service -->|optional connector; no demo credentials| carrier[Carrier API boundary]
  contract_service --> outbox_fleet[Each participating service's own<br/>transactional outbox and relay]
  pricing_service --> outbox_fleet
  operation_service --> outbox_fleet
  billing_service --> outbox_fleet
  workflow_service --> outbox_fleet
  esign_service --> outbox_fleet
  outbox_fleet --> kafka[Kafka<br/>udpt.domain.events]
  kafka --> audit_consumer[Audit consumer]
  kafka --> notification_consumer[Notification consumer]
```

Each service uses only its named database, with its own credentials; there are no shared tables or cross-service joins. Local Compose runs one PostgreSQL process and one Kafka broker. E-Sign uses a simulated provider in demo mode; carrier calls are disabled without provider credentials.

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

The current local verification snapshot was recorded on **6 December 2026**:

| Check | Result |
|---|---|
| Backend unit and integration tests | 218 passed (199 unit, 19 integration) against a clean, isolated Compose stack |
| Demo fixture isolation | Contract, pricing, billing, and operations fixture seeders run only when `DEMO_MODE=true`; legacy supplemental fixture pricing is also disabled otherwise |
| Service authentication | Workflow Service now applies the shared auth middleware; request assertions are checked against the receiving service key |
| Shipment-document security path | Real ClamAV EICAR detection passed; clean PDF upload/download through MinIO passed; private response headers passed; reconciliation found the bucket and zero old orphan objects |
| Frontend tests and production build | 54 tests across 20 files; TypeScript checks and `npm run build` passed |
| Local read-only API load smoke | 1,000 requests, concurrency 10; 1,000 successes; 487.67 requests/s, p95 35.4 ms |
| Local PostgreSQL restore rehearsal | All eight service databases restored from checksum-verified archives; a dataset marker and gateway health were verified afterward |
| Docker Desktop | Official Apple Silicon 4.101.0 install passed strict signature and Gatekeeper checks; Docker Engine 29.10.1 available |
| Python/runtime quality | Ruff check/format across 298 files, `compileall`, Docker Compose validation, backup/restore shell syntax, and `git diff --check` passed |
| Browser role flows and dependency scans | Five browser flows and npm/Python/Bandit scans passed at the preceding review checkpoint; see [Production Readiness](docs/PRODUCTION_READINESS.md) for scope and limitations |

Re-run the focused suites with:

```sh
# Frontend
cd frontend
npm ci
npm test
npm run build
cd ..

# Backend unit tests (after installing project test dependencies)
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -c backend/constraints-py311.txt -e ".[test]" -e backend/libs/udpt_common
env -u DEBUG pytest backend/tests/unit -q
```

The checked-in [Python 3.11 constraints](backend/constraints-py311.txt) pin the combined test and service dependency resolution; Docker images and CI installs use the same file. Refresh the pins deliberately with `make lock-python` (requires `uv` and package-index access), review the resulting diff, and run the CI checks. The hashes in that file document approved package artifacts; installs use it as a constraints file and do not enable pip's `--require-hashes` mode.

The live-stack integration suite requires Docker and a clean isolated test stack. See the [integration test fixtures](backend/tests/fixtures/README.md) and [CI workflow](.github/workflows/ci.yml) for the project’s checks.

These are local demo checks, not production certification. Independent penetration testing, production-scale load, HA failover/recovery on the target infrastructure, and live FedEx/VNPT/IoT credentials remain required before real customer data is used. The Compose topology is single-instance.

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
- Shipment PDF uploads require a private ClamAV scanner; uploads fail closed until it is configured. The [document operations runbook](docs/SHIPMENT_DOCUMENT_OPERATIONS.md) describes the optional local scanner profile and dry-run cleanup command.
- Quote requests capture route, cargo-ready date, package count, gross weight, volume, dangerous-goods status, and special handling for Sales follow-up; they do not return a freight rate, reserve capacity, or book a carrier. There is no public self-registration: Admin must link an existing OIDC subject to an active customer-master record after the organization's out-of-band identity check. This app records that check but does not independently verify a person with the IdP or customer.
- Email and SMS are not configured; quote and shipment notifications are in-app only.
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
| [Shipment and quote-request portal](docs/SHIPMENT_CUSTOMER_PORTAL.md) | Public tracking, account-scoped access, customer claims and documents, and quote-request intake |
| [Shipment document operations](docs/SHIPMENT_DOCUMENT_OPERATIONS.md) | Customer pagination, fail-closed ClamAV scanning, and dry-run orphan reconciliation |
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
  e2e/                     Playwright role, responsive, and accessibility checks
config/                    Demo data, state machines, and workflow definitions
data/                      Reference dataset, provenance, and plain-language guide
docker-compose.yml         Local multi-service demo stack
infra/k8s/                 Kubernetes base manifests and course overlay
design-system/             Shared visual tokens and design guidance
scripts/                   Data, load, backup, restore, outbox, and DLQ operations
docs/
  screenshots/             README screenshots from the local demo
  INTEGRATIONS/             Identity, carrier, shipment, and e-sign boundaries
  *.md                     Architecture, operations, and course materials
```

Start with [`docs/SERVICE_MAP.md`](docs/SERVICE_MAP.md) to find a use case's service, route, database, and frontend page. Each backend service follows the same broad layering convention: API routes → domain service logic → repository/database, with Pydantic schemas at request boundaries.

## License

The application code is provided under the [MIT License](LICENSE). The repository-level license does not grant additional rights to third-party data; see [data/README.md](data/README.md) for the UN/LOCODE notice.
