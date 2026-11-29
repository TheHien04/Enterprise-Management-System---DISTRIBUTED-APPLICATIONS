# Shipment Visibility Page

**Product context:** an operations control tower for shipment records and normalized carrier or team events. A carrier feed is not live unless a provider adapter is configured and its last successful sync is shown.

## Data and interaction rules

- Treat shipment records and event timeline entries as the source of truth. Every event displays its source and event time.
- Show DCSA 2.2-aligned event fields (`eventType`, `eventClassifierCode`, event code, event time and UN/LOCODE). Store the normalized operational milestone separately; never infer the business milestone from an unfamiliar provider code.
- Explain the SLA risk rule beside the result. Use “watch” or “late” only from planned delivery time and the latest explicitly recorded estimate. Do not label this result as AI prediction.
- Make missing carrier integrations visible. Manual events must be labeled as operations entries; do not imply GPS, sensor, carrier webhooks, or proof of delivery.
- Keep the route as named UN/LOCODE endpoints and a static connector. Do not render a moving dot or live map without current position data.

## Page layout

- Use the shared page header and the project navy, teal, and cargo-gold tokens.
- Keep summary metrics tied to the currently loaded result set and label the scope.
- Place search and keyboard-operable status filters above a horizontally scrollable shipment table.
- Open a detail panel with the route, scheduled and estimated delivery, explainable risk, and reverse-chronological event timeline.
- On narrow screens, stack the detail panel under the table; keep forms single-column and actions touchable.
- Respect reduced motion and show explicit loading, error, and empty states.
