# Operations Page Overrides

**Product context:** authenticated logistics operations console for contract-based volume capture. This page does not receive GPS pings, carrier events, ETAs, proof-of-delivery images, or real-time shipment statuses.

## Reference patterns

- [DHL MySupplyChain](https://www.dhl.com/us-en/home/supply-chain/mysupplychain.html): combine operational visibility, reports, and analytics in one customer workspace.
- [FedEx Advanced Tracking](https://www.fedex.com/en-us/tracking/advanced.html): make filters, saved views, and exports easy to reach for users reviewing many records.
- [UPS supply chain visibility](https://www.ups.com/us/en/insights-resources/supply-chain-visibility): present transport and exception information without claiming data a connected source does not provide.

Apply these information architecture patterns to the existing operations records. Do not reuse logos, brand assets, page copy, or imply parcel tracking / live telemetry.

## Page-specific visual rules

- Preserve the project navy, teal, and amber tokens; use teal for selected state and action, amber/red only for exception severity.
- Use the existing sans-serif application font for headings and body text; reserve the monospace token for contract and location codes.
- Keep the page full width within the authenticated shell. At desktop, show monthly volume trend and route-lane summary in two balanced cards; collapse to one column below 640px.
- Use compact but readable charts. Pair each bar with its period and exact quantity; list route endpoints as named text with a visible connector.
- Keep filters above the records table and keep export beside the table title. Provide a visible result count, clear action, empty state, and error state.
- Use actual volume records only. Label metrics as recorded quantity / operations records, never as shipments in transit, ETA, or delivered count.
- Respect `prefers-reduced-motion`; the route connector is static and bar resizing is a short optional transition.
