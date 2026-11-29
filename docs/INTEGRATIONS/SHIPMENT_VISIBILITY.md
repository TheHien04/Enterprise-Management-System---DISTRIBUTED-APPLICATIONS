# Shipment visibility integrations

This guide describes what is implemented in the coursework stack and how to try it locally. The integrations are opt-in: a carrier name by itself does not create a provider connection, and the demo has no FedEx credentials or physical sensor.

## FedEx tracking snapshot

The backend has an adapter for FedEx Basic Integrated Visibility. It uses the server-side API key/secret to obtain an OAuth token, requests detailed scans, and stores actual scan events and the carrier's ETA separately. In the shipment view, an Operations or Admin user can select a FedEx shipment and choose **Sync FedEx now**.

To enable it:

1. Create a FedEx Developer Portal project, request the Basic Integrated Visibility API, and obtain authorized sandbox credentials for the relevant account.
2. Set `FEDEX_API_KEY`, `FEDEX_SECRET_KEY`, and `FEDEX_ENVIRONMENT=sandbox` in the protected `.env` file. Keep secrets out of Git and browser configuration.
3. Rebuild the service with `docker compose up -d --build operation-service`.
4. Create a shipment with `carrier_name` set to `FedEx` and a tracking number accepted by the configured sandbox account, then request a sync from the Operations UI.

This is an operator-triggered snapshot. FedEx Advanced Integrated Visibility push is also implemented as a separate callback at `POST /api/v1/webhooks/fedex/aiv`. The gateway currently verifies `fdx-signature` as base64 HMAC-SHA256 over the exact request bytes using the configured AIV security token, then relays the unchanged body through signed internal service authentication. FedEx's public support page confirms an HMAC-based base64 signature, but this algorithm choice has not been exercised against a tenant callback; confirm it with FedEx's **Try this webhook** before relying on it. The Operation Service normalizes `scanEvent`, `previousEvents`, and ETA updates, appends source-attributed records idempotently, and acknowledges authenticated setup/control callbacks without treating them as shipments. It does not persist raw provider bodies or recipient/POD details.

To enable AIV, first provision the separate Advanced Integrated Visibility product and subscription in an eligible FedEx organization. FedEx currently limits webhook access to U.S.-based billing and shipping accounts and eligible services; a Vietnam-only account does not meet that stated prerequisite. Configure a public HTTPS URL that routes to the gateway callback, and set `FEDEX_WEBHOOK_SECURITY_TOKEN` in the protected gateway environment. The token must meet FedEx's required 26–100 character length and uppercase/lowercase/digit rules. Do not expose it to the frontend or reuse the API OAuth secret. This local project has no FedEx organization, account, license, or tenant, so the callback has not been verified through FedEx's **Try this webhook** or production delivery. The local endpoint returns 503 when its token is unset.

## Customer shipment access and notifications

In the demo, sign in as `admin01`, open a shipment, and set **Customer portal access** to `customer01` with a demo verification reference such as `DEMO-<ticket>`. The subject mapping is recorded in the audit trail. Sign in as `customer01`: the customer endpoint returns only assigned shipments and sanitized actual milestones. An unassigned shipment is returned as not found. Customer milestone notifications are delivered in-app through Notification Service; no email/SMS provider is configured.

For a shared OIDC deployment, use the stable, signed `sub` claim from the real identity provider. The admin's verification note records the external check; the application does not query the provider's directory to verify that subject. Confirm the subject out of band before assigning shipment visibility.

## Reefer telemetry demo

1. Sign in as `admin01`, open a shipment, and provision a reefer sensor. Set the temperature range from that shipment's operating instructions; the UI default is only a demo value.
2. Copy the one-time bearer token into a device secret store. The API stores only its hash. Admins can rotate or revoke it later; rotation immediately invalidates the old token.
3. Configure a device to send an HTTPS `POST` to the webhook path shown in the UI. For local-only testing, the gateway is at `http://127.0.0.1:8080`:

```sh
curl -X POST 'http://127.0.0.1:8080/api/v1/webhooks/reefer-devices/DEVICE_UUID/readings' \
  -H 'Authorization: Bearer DEVICE_TOKEN' \
  -H 'Content-Type: application/json' \
  -d '{"source_event_id":"sensor-reading-001","temperature_c":4.2,"humidity_pct":61,"observed_at":"2026-11-29T08:30:00Z"}'
```

The device event ID is idempotent per sensor. Readings with timestamps more than ten minutes ahead or older than thirty days are rejected. Readings outside the configured range create an equipment exception; mapped customers receive a sanitized in-app update, while operations/admin users can inspect the detailed reading. The device bearer credential is rate-limited at the gateway, and external devices must use HTTPS. The current service accepts submitted sensor readings; it does not connect to a physical device vendor or guarantee a cold-chain standard.

## ETA/risk semantics and standards boundary

The displayed carrier ETA is supplied by FedEx after a successful API sync or authenticated AIV callback. SLA risk is an explainable deterministic rule comparing the most recently observed carrier ETA and the planned deadline, plus actual exception milestones. It is not an ML prediction or equivalent of FedEx Surround. No labeled shipment history is configured for a validated prediction model.

Operations, Directors, and Admins can use **Check forecast** in shipment details to request an hourly forecast near the latest ETA (or planned arrival if no carrier ETA exists). The API uses the destination UN/LOCODE coordinates and reports a separate weather context level (`LOW`, `ELEVATED`, `SEVERE`, or `UNKNOWN`) from weather code, precipitation, and wind-gust thresholds. It does not modify the stored ETA or SLA risk. The forecast covers a point at the destination, not the route, ports, or carrier network; a target outside the provider's 16-day horizon returns `UNKNOWN`. Requests send the destination coordinates to Open-Meteo, use its public forecast endpoint, and do not store provider responses. The UI credits Open-Meteo under CC BY 4.0 and identifies the risk indicator as this application's threshold calculation. The free API is limited to non-commercial use; any commercial deployment needs an appropriate paid API plan and compliance with the provider's current terms and service limits.

The shipment event fields are DCSA-aligned but have not passed conformance certification. DCSA certification requires passing scenarios for a specific standard, major version, role, and applicable module/scope; certification is not inferred from internal field names or unit tests. The reefer table and webhook are the project's own ingestion boundary, not a claim of DCSA Track & Trace 3.0 compliance. The DCSA 3.0 announcement describes IoT/reefer event additions and a staged availability plan; access to a documented standard does not establish implementation conformance.

## Provider and standards references

- [FedEx Basic Integrated Visibility](https://developer.fedex.com/api/en-as/catalog/track.html) — tracking status, estimated delivery, and detailed scan behavior.
- [FedEx API authorization](https://developer.fedex.com/api/en-na/catalog/authorization/docs.html) — OAuth bearer-token flow and token lifecycle.
- [FedEx Advanced Integrated Visibility](https://developer.fedex.com/api/en-us/webhookmarketing.html) — separately provisioned near-real-time webhook product.
- [FedEx webhook developer guide](https://developer.fedex.com/api/en-gm/guides/webhook-developer-guide.html) — merge each payload and process both `scanEvent` and `previousEvents`.
- [FedEx webhook support](https://developer.fedex.com/api/en-us/support.html) — callback signature and account/product prerequisites.
- [FedEx webhook service description](https://developer.fedex.com/api/en-us/legal/ShipmentVisibilityWebhookServiceDescription.html) — subscription scope and eligible services.
- [Open-Meteo Forecast API](https://open-meteo.com/en/docs) — hourly weather variables and up-to-16-day forecast window.
- [Open-Meteo Terms](https://open-meteo.com/en/terms) and [CC BY 4.0 licence](https://open-meteo.com/en/license) — free API is non-commercial; API data needs attribution and a licence link.
- [DCSA Track & Trace 3.0.0 announcement](https://dcsa.org/newsroom/track-and-trace-3-0-0-iot-reefer-visibility) — IoT/reefer event scope and staged availability.
- [DCSA Conformance](https://dcsa.org/standard-conformance) — formal scenario, version, and scope-specific certification process.
