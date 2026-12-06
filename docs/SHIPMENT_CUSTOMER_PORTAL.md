# Customer shipment portal

This module adds the basic self-service features customers commonly expect from a freight portal: public reference lookup, account-scoped shipment visibility, shared shipment documents, customer issue reporting, and CSV export. It is implemented as a vertical flow through the React app, API Gateway, Operations service, PostgreSQL, and private object storage.

The commercial front door also accepts a **quote request** from a signed-in Customer account. Portal access must already have been provisioned; there is no public guest form. An Admin links the login's OIDC `sub` to one active customer-master record after completing the organization's out-of-band identity check, and records a verification reference. Operations resolves that subject against Contract Service over signed service-to-service HTTP before accepting each quote request. The customer name and ID are taken from the customer master; the browser cannot submit or override the company identity. Cargo details include optional package count, gross weight, volume, dangerous-goods status, and special handling. Sales reviews the freight brief and records a customer-facing response in the app. No price is calculated, capacity is reserved, or freight is booked by this workflow.

## Customer journey

1. An unauthenticated visitor can enter an exact shipment or tracking reference on `/`.
2. The gateway applies an IP-based Redis limit of 15 lookups per minute and signs the request to Operations. If Redis is unavailable, public lookup fails closed.
3. Operations returns a deliberately small projection: shipment reference, carrier, mode, origin/destination UN/LOCODE, status/risk, planned/estimated arrival, and latest actual milestone. Customer references, user IDs, event descriptions, reefer values, and internal risk explanations are excluded.
4. A signed-in Customer sees only shipments assigned to that OIDC subject by an Admin after separate identity verification. Customer documents, claims, and exports use the same subject-scoped access. For quote requests, the same subject must also have an active link to an active customer-master record.
5. A Customer can submit an issue against an assigned shipment. Operations/Admin can move `OPEN` to `UNDER_REVIEW`, `NEED_INFORMATION`, `RESOLVED`, or `REJECTED`; `UNDER_REVIEW` and `NEED_INFORMATION` can move between each other or to a terminal state. Resolved and rejected claims cannot be reopened. Changes are audit logged.
6. Operations/Admin can upload a PDF up to 10 MiB to private object storage. The app validates filename, content type, PDF signature, size, and shipment existence. Downloads pass through the gateway and are authorized against shipment ownership before object storage is read.
7. Customers can opt out of future in-app shipment milestone notifications. The consumer reads this preference before creating a customer notification; historical inbox items remain available. Email and SMS channels are not configured.
8. A Customer can submit a quote request using approved locations from the project's UN/LOCODE reference data. Contract Service resolves the authenticated OIDC subject to an active customer master over an HMAC-signed internal request; if the account is unlinked, suspended, or the service is unavailable, Operations rejects the request rather than trusting browser-supplied company data. Sales can review and respond; the requester sees the status and response in their own queue. Existing requests created before this identity check remain readable and are explicitly marked unverified.

Customer shipment exports include the currently loaded, filtered set. The current Customer API returns at most the latest 200 assigned shipments; a production-scale export needs cursor pagination or a dedicated asynchronous export job.

## Endpoints

| Gateway endpoint | Access | Purpose |
|---|---|---|
| `GET /api/v1/public/tracking/{reference}` | Public, Redis-limited | Safe exact-reference lookup |
| `GET /api/v1/operations/shipments/customer` | Customer | List only mapped shipments |
| `GET /api/v1/operations/shipments/documents?shipment_id=…` | Customer / Operations / Admin | List shipment documents; Customer results are scoped to their subject |
| `GET /api/v1/operations/shipments/documents/{id}/download` | Customer / Operations / Admin | Authorized PDF download |
| `POST /api/v1/operations/shipments/{id}/documents` | Operations / Admin | Upload a PDF document |
| `GET /api/v1/operations/shipments/claims` | Customer / Operations / Admin | List subject-scoped or staff claims |
| `POST /api/v1/operations/shipments/{id}/claims` | Customer | Submit a claim against an assigned shipment |
| `PATCH /api/v1/operations/shipments/claims/{id}` | Operations / Admin | Advance claim lifecycle and record resolution note |
| `GET /api/v1/operations/quote-requests` | Customer / Sales / Director / Admin | Customer sees own requests; authorized staff see the review queue |
| `POST /api/v1/operations/quote-requests` | Customer | Submit a freight brief for Sales follow-up |
| `PATCH /api/v1/operations/quote-requests/{id}` | Sales / Admin | Advance request status and record a customer-facing note |
| `GET /api/v1/customers/{customer_id}/portal-accounts` | Admin | Review linked and revoked portal identities |
| `POST /api/v1/customers/{customer_id}/portal-accounts` | Admin | Record verified OIDC subject and out-of-band verification reference |
| `DELETE /api/v1/customers/{customer_id}/portal-accounts/{account_id}` | Admin | Revoke portal identity access while retaining audit history |

## Data and integration boundaries

- Transport mode (`ROAD`, `RAIL`, `SEA`, `AIR`, `MULTIMODAL`, or `NOT_SPECIFIED`) is shipment metadata. It does not imply a carrier schedule, reservation, or live service connection.
- Public and customer tracking show recorded carrier or Operations milestones. They do not show live GPS positions.
- The portal does not return negotiated prices or create carrier bookings. The quote-request form is an inquiry intake only. Binding offers still need approved pricing and commercial review; capacity and bookings need a verified carrier integration.
- Customer portal identity linking is not automatic IdP or legal-identity verification. The Admin records the OIDC subject and an out-of-band verification reference; the organization must define and perform that verification process. Active subjects are unique across customer accounts; access revocations are retained and take effect on the next quote identity lookup.
- Legacy quote requests with no customer-master ID remain marked as identity-unverified; the migration does not guess or silently backfill a legal customer based on a free-text company name.
- Email and SMS delivery are not enabled. Shipment alerts remain in-app notifications when an event contains a verified customer subject.
- Documents are PDFs only and use the configured private RustFS/MinIO bucket. Object storage and relational metadata are separate systems, so production operation needs an orphan-object reconciliation/retention policy.

## External product patterns reviewed

The page organization follows common self-service patterns observed in [DHL's Vietnam portal](https://www.dhl.com/vn-vi/home.html?locale=true), [Kuehne+Nagel myKN](https://www.kuehne-nagel.com/digital-services/mykn), [Maersk shipment tracking and self-service](https://www.maersk.com/support/get-started), and [DSV myDSV](https://www.dsv.com/en/digital-solutions/mydsv). This project implements a bounded coursework subset; it does not claim feature or service parity with those providers.
