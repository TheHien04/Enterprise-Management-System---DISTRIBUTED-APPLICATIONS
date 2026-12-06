# Service Map — Bản đồ module cho team

File này giúp mỗi thành viên **tìm đúng folder trong 30 giây**.

Mỗi dòng liên kết: **Use case → Service → Folder → Gateway route → Port → Owner**.

Phân công chi tiết: **[TEAM_ASSIGNMENT.md](./TEAM_ASSIGNMENT.md)**

---

## Quick index

| Nếu bạn làm… | Folder | Gateway route | Port | Owner |
|--------------|--------|---------------|------|-------|
| Khách hàng, HĐ, phụ lục | `backend/services/contract-service/` | `/api/v1/customers`, `/api/v1/contracts` | 8001 | **Hien** |
| Catalog, bảng giá | `backend/services/pricing-service/` | `/api/v1/pricing/*` | 8002 | **Tan** |
| Sản lượng, khóa kỳ, shipment visibility | `backend/services/operation-service/` | `/api/v1/operations/*` | 8003 | **Tan** |
| Bảng kê, điều chỉnh | `backend/services/billing-service/` | `/api/v1/billing/*` | 8004 | **Khoi** |
| Engine phê duyệt | `backend/services/workflow-service/` | `/api/v1/workflows/*` | 8005 | **Khoi** |
| Thông báo | `backend/services/notification-service/` | `/api/v1/notifications/*` | 8006 | **Tan** |
| Audit log | `backend/services/audit-service/` | `/api/v1/audit/*` | 8007 | **Hieu** |
| Event observability | `backend/gateway/app/api/observability.py` | `/api/v1/observability/overview` | 8080 | Director/Admin |
| Ký số | `backend/services/esign-service/` | `/api/v1/esign/*` | 8008 | **Tan** |
| Login, JWT, proxy | `backend/gateway/` | `/api/v1/auth/login` | 8080 | **Hien** |
| Web UI (core) | `frontend/src/pages/` | — | 5173 | **Hien** (layout, dashboard, contracts…) |
| Web UI (billing/approvals) | `frontend/src/pages/billing/`, `approvals/` | — | 5173 | **Khoi** |
| Web UI (pricing/ops) | `frontend/src/pages/pricing/`, `operations/` | — | 5173 | **Tan** |
| Web UI (notify/esign) | `frontend/src/pages/notifications/`, `esign/` | — | 5173 | **Tan** |
| Web UI (audit) | `frontend/src/pages/audit/` | — | 5173 | **Hieu** |

---

## Layer convention (mọi microservice)

```
app/
├── api/v1/           ← HTTP routes (mỏng — delegate sang services)
├── core/             ← config, dependencies
├── domain/           ← enums, state registry
├── models/           ← SQLAlchemy ORM
├── schemas/          ← Pydantic DTO
├── services/         ← ★ Business logic
├── repositories/     ← DB queries
├── consumers/        ← Kafka (nếu có)
└── db/               ← session, base
```

**Rule:** Routes không chứa business rules. Dùng `udpt_common.StateMachine` + `config/state_machines.json`.

---

## Contract Service — UC-01, 02, 03

| UC | Req | Entry point |
|----|-----|-------------|
| UC-01 Customers | 4.1 | `app/api/v1/customers.py` → `services/customer_service.py` |
| UC-02 Contracts | 4.2 | `app/api/v1/contracts.py` → `services/customer_service.py` |
| UC-03 Appendices | 4.3 | `app/api/v1/contracts.py` (appendices routes) |

| | |
|--|--|
| **State machine** | `config/state_machines.json` → `contract`, `appendix` |
| **Rules** | CTR-01 → CTR-07 |
| **DB** | `contract_db` — `customers`, `customer_portal_accounts`, `contracts`, `contract_appendices`, `contract_attachments` |
| **Seed** | `app/services/seed.py` |
| **Internal API** | `app/api/v1/internal.py` (workflow callback, appendices for billing, signed quote-request customer lookup) |

---

## Pricing Service — UC-04

| UC | Req | Entry point |
|----|-----|-------------|
| UC-04 Price lists | 4.4 | `app/api/v1/price_lists.py` → `services/price_list_service.py` |
| Catalog | — | `app/api/v1/catalog.py` → `services/catalog_service.py` |

| | |
|--|--|
| **State machine** | `price_list` |
| **Rules** | PRC-01 → PRC-06, **SC-02** |
| **DB** | `pricing_db` — `services`, `price_lists`, `price_list_items` |
| **Internal** | `app/api/v1/internal.py` (workflow callback) |

---

## Operation Service — UC-05

| UC | Req | Entry point |
|----|-----|-------------|
| UC-05 Volumes & periods | 4.5 | `app/api/v1/operations.py` → `services/operation_service.py` |
| Shipment visibility | — | `app/api/v1/shipments.py` → `services/shipment_service.py` |

| | |
|--|--|
| **State machine** | `volume_period` |
| **Rules** | VOL-01 → VOL-04 |
| **DB** | `operation_db` — `billing_periods`, `volume_records`, `shipments`, `shipment_events`, `reefer_devices`, `reefer_readings` |
| **Distributed events** | `SHIPMENT_CREATED`, `SHIPMENT_EVENT_RECORDED` use the local transactional outbox and `udpt.domain.events`; Notification Service creates operator alerts and assigned-customer in-app updates |
| **Tracking boundary** | Optional FedEx Basic Integrated Visibility snapshot plus HMAC-authenticated Advanced Integrated Visibility callback (licensed product required); on-demand destination weather context; DCSA-aligned events and bearer-authenticated reefer telemetry ingestion; no connected device or DCSA conformance claim |
| **Seed** | `seed_operation_data()` trong `operation_service.py` |

---

## Billing Service — UC-06

| UC | Req | Entry point |
|----|-----|-------------|
| UC-06 Billing sheets | 4.6 | `app/api/v1/billing_sheets.py` → `services/billing_service.py` |
| Adjustments | 4.6 | `/{sheet_id}/adjustments` |
| Workflow callback | — | `app/api/v1/internal.py` |

| | |
|--|--|
| **State machine** | `billing_sheet` (approval, signing, issuance) |
| **Rules** | PAY-01 → PAY-07, **SC-03**, **SC-04**, **SC-10** |
| **DB** | `billing_db` — `billing_sheets`, `billing_sheet_items`, `billing_adjustments` |

---

## Workflow Service — UC-07

| UC | Req | Entry point |
|----|-----|-------------|
| UC-07 Workflow engine | 4.7 | `app/api/v1/workflows.py` → `services/workflow_engine.py` |

| | |
|--|--|
| **Config** | `config/workflow_definitions.json` |
| **Rules** | APR-01 → APR-07, **SC-05**, **SC-08**, **SC-09** |
| **DB** | `workflow_db` — `workflows`, `workflow_steps`, `workflow_logs` |

---

## E-Sign Service — UC-08

| UC | Req | Entry point |
|----|-----|-------------|
| UC-08 Signing sessions | 4.8 | `app/api/v1/signing_sessions.py` → `services/signing_service.py` |

| | |
|--|--|
| **Rules** | PAY-06, PAY-07, **SC-06** |
| **DB** | `esign_db.signing_sessions` |
| **Callback** | Callback nội bộ có HMAC tới billing; endpoint giả lập chỉ bật với `DEMO_MODE=true` |

---

## Notification Service — UC-09

| UC | Req | Entry point |
|----|-----|-------------|
| UC-09 Notifications | 4.9 | `app/api/v1/notifications.py` + `consumers/notification_consumer.py` |

| | |
|--|--|
| **Rules** | APR-07, **SC-07** |
| **DB** | `notification_db.notifications` |
| **Events** | Kafka topic `udpt.domain.events` |

---

## Audit Service — UC-10

| UC | Req | Entry point |
|----|-----|-------------|
| UC-10 Audit trail | 4.10 | `app/api/v1/audit.py` + `consumers/audit_consumer.py` |

| | |
|--|--|
| **Gateway** | Idempotency Redis tại `backend/gateway/app/main.py` |
| **Helper** | `backend/libs/udpt_common/udpt_common/audit_helper.py` |
| **DB** | `audit_db.audit_logs` |

---

## Gateway

| Chức năng | File |
|-----------|------|
| Login / JWT | `app/api/auth.py` |
| Admin users | `app/api/admin.py` |
| Proxy + method/resource RBAC | `app/main.py` → `app/core/rbac.py` |
| Idempotency | Redis cache trong `main.py` |

---

## Frontend — page map

| Màn hình | Route | File |
|----------|-------|------|
| Login | `/login` | `pages/auth/LoginPage.tsx` |
| Dashboard | `/dashboard` | `pages/dashboard/DashboardPage.tsx` |
| Customers | `/customers` | `pages/customers/` |
| Contracts | `/contracts`, `/contracts/:id` | `pages/contracts/` |
| Appendices | `/appendices`, `/appendices/:id` | `pages/contracts/AppendicesPage.tsx` |
| Price lists | `/pricing`, `/pricing/:id` | `pages/pricing/` |
| Volumes | `/operations` | `pages/operations/VolumesPage.tsx` |
| Shipment visibility | `/shipments` | `pages/shipments/ShipmentsPage.tsx` |
| Billing | `/billing`, `/billing/:id` | `pages/billing/` |
| E-Sign | `/esign` | `pages/esign/EsignPage.tsx` |
| Approvals | `/approvals` | `pages/approvals/ApprovalsPage.tsx` |
| Notifications | `/notifications` | `pages/notifications/` |
| Audit | `/audit` | `pages/audit/AuditPage.tsx` |
| Event Observatory | `/observability` | `pages/observability/EventObservatoryPage.tsx` |
| Admin | `/admin` | `pages/admin/AdminPage.tsx` |
| 403 Forbidden | `/forbidden` | `pages/errors/ForbiddenPage.tsx` |

| Shared | Path |
|--------|------|
| API client | `src/api/modules/` by domain, re-exported through `src/api/modules.ts` |
| RBAC config | `src/config/rbac.ts` |
| Auth | `src/context/AuthContext.tsx` |
| i18n | `src/i18n/messages.ts` |
| UI components | `src/components/ui/` |

---

## Shared resources (cả team)

| Resource | Path |
|----------|------|
| State machines | `config/state_machines.json` |
| Workflow templates | `config/workflow_definitions.json` |
| Demo seed records | `config/seed_data.json` |
| Acceptance scenario inventory | `backend/tests/fixtures/scenarios.json` |
| Shared Python lib | `backend/libs/udpt_common/` |

---

## Test scenarios (demo checklist)

| ID | Scenario | Owner service |
|----|----------|---------------|
| SC-01 | Submit HĐ không attachment → 422 | contract |
| SC-02 | Bảng giá chồng lấn → 409 | pricing |
| SC-03 | Billing HĐ hết hạn → 422 | billing |
| SC-04 | snapshot_unit_price không đổi | billing |
| SC-05 | Approve đồng thời → 409 | workflow |
| SC-06 | E-sign FAILED → retry | esign + billing |
| SC-07 | Notification health | notification |
| SC-08 | Sai người duyệt → 403 | workflow |
| SC-09 | Idempotency key | gateway + workflow |
| SC-10 | Phụ lục Oct/2026, bill Sep → giá cũ | contract + billing |
| SC-11 | Role, ownership, and internal route boundaries | gateway + workflow |
| SC-12 | UN/LOCODE reference search and transportation route validation | operation-service |

**Chạy test:** `pytest backend/tests/integration/test_scenarios.py -v` (cần `make up`)
