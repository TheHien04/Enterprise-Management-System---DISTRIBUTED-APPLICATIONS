# Logistics ABC — Distributed Operations Platform

A coursework-scale logistics platform that connects customer and contract setup, approvals, shipment operations, service pricing, billing, notifications, and audit history in one role-aware web application.

> **Status:** built for the Distributed Applications course and local evaluation. It is not certified or ready for production use with real customer, contract, shipment, or payment data. See [Production Readiness](docs/PRODUCTION_READINESS.md).

## Product tour

Sales staff set up customers and freight agreements. Legal, managers, and directors review assigned work. Operations records shipment milestones and service quantities. Accounting reconciles those quantities against contract-linked prices and prepares billing statements. Customers can see only shipments linked to their account. Admins inspect event delivery and replay eligible dead-letter work.

The screenshots below were captured from the running local demo on **29 November 2026**. The demo data and carrier are synthetic; shipment status is event-driven sample data, not live GPS tracking.

<details>
<summary><strong>Sales — agreement-to-billing workspace</strong></summary>

![Sales dashboard from the local demo](docs/screenshots/sales-dashboard.jpg)

</details>

<details>
<summary><strong>Operations — shipment visibility and service activity</strong></summary>

![Operations shipment dashboard from the local demo](docs/screenshots/operations-dashboard.jpg)

</details>

<details>
<summary><strong>Customer — account-scoped shipment portal</strong></summary>

![Customer shipment portal from the local demo](docs/screenshots/customer-shipments.jpg)

</details>

## What each role does

| Role | Typical work |
|---|---|
| Sales staff | Maintain customer records, create freight agreements, and submit them for review |
| Legal | Review assigned agreement terms and request changes or approve |
| Sales manager | Review assigned commercial approvals |
| Director | Complete the final approval stage and view executive-level work |
| Operations | Record shipment milestones, service quantities, and reefer readings in the demo |
| Accounting | Reconcile contract prices and recorded activity into billing statements |
| Customer | Search shipments associated with the customer account and view safe status updates |
| Admin | Review event-delivery health and manage permitted dead-letter replay actions |

Access is enforced by role and customer subject mapping. A role only sees the routes and records authorized for that identity; the UI is not the authorization boundary.

## Workflow at a glance

```mermaid
flowchart LR
  A[Sales: customer and agreement] --> B[Legal / Manager / Director: review]
  B --> C[Operations: shipment events and quantities]
  C --> D[Pricing: contract-linked rates]
  D --> E[Accounting: reconcile and bill]
  E --> F[Customer: scoped shipment updates]
  B -. asynchronous audit and notifications .-> G[Kafka consumers]
```

## Architecture

The repository is a monorepo containing a React/TypeScript web client, a FastAPI API Gateway, eight independently runnable domain services, shared Python utilities, and local infrastructure.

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
| Browser review | Sales dashboard, Operations dashboard, and Customer shipment portal captured from the running local demo |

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
  gateway/              API Gateway
  services/             Eight FastAPI domain services
  libs/udpt_common/     Shared backend utilities
  tests/                Unit and live-stack integration tests
frontend/                React + TypeScript application
config/                  Demo seed and workflow configuration
data/                    Location reference dataset and provenance
infra/k8s/base/          Kubernetes base manifests
infra/k8s/overlays/      Course-demo overlay
scripts/                 Data, backup, restore, and event operations
docs/                    Architecture, operations, and course materials
```

## License

The application code is provided under the [MIT License](LICENSE). The repository-level license does not grant additional rights to third-party data; see [data/README.md](data/README.md) for the UN/LOCODE notice.
