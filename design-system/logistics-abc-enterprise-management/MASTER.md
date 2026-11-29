# Logistics ABC — Command Center Design System

**Product:** Enterprise logistics management workspace
**Visual direction:** Global freight command center; editorial hierarchy, route-map geometry, operational clarity
**Primary audience:** Sales, legal, operations, finance, directors, and administrators

## Reference systems

- [Singapore Government Design System v3](https://www.designsystem.tech.gov.sg/) for shared design tokens, consistent patterns, mobile reflow, and accessibility by default.
- [Google Material 3 Expressive](https://m3.material.io/) for adaptive components, typography hierarchy, and restrained motion.
- [Atlassian Design System](https://atlassian.design/) for enterprise content clarity, reusable patterns, responsive grids, and accessibility guidance.

The Logistics ABC palette and freight workflows stay grounded in the product's own identity and business rules.

## Design intent

Make every screen feel like part of one international logistics platform. Use deep port navy, sea-glass teal, and restrained cargo gold. Pair strong page identity with fast, readable work surfaces. High-impact decoration belongs in the page frame; tables, forms, and decisions stay calm and legible.

Do not present mock values as live telemetry. Label activity using the source and current record state. Do not imply GPS tracking when the product only stores route or volume records.

## Tokens

The canonical runtime tokens live in `frontend/src/styles/tokens.css`. Shared component styling lives in `frontend/src/styles/global.css`, with the logistics product and responsive page refinements in `frontend/src/styles/enterprise.css`.

| Role | Token | Use |
|---|---|---|
| Deep port navy | `--navy-950` / `--navy-900` | Navigation, page banners, high-contrast data headers |
| Sea-glass teal | `--teal-600` / `--teal-400` | Primary action, active route, selected navigation |
| Cargo gold | `--gold-500` / `--gold-400` | Small signal, sequence marker, secondary emphasis |
| Workspace canvas | `--bg` / `--bg-subtle` | Main app and quiet section backgrounds |
| Raised surfaces | `--surface` / `--surface-elev` | Cards, menus, modals, data grids |
| Semantic state | `--success`, `--warning`, `--danger`, `--info` | Status, urgency, validation |
| Motion | `--transition` / `--transition-slow` | Small feedback and page changes |

Typography uses DM Sans for interface text and IBM Plex Mono for route labels, record IDs, and operational metadata. Keep numeric IDs and timestamps visually distinct from descriptive copy.

## Shared page pattern

1. Every operational route starts with the shared command page header: translated eyebrow, strong title, useful subtitle, optional primary action, a page code, and a quiet route-map motif.
2. Place summary metrics or actionable filters next, only when they help the task.
3. Use raised cards to group forms, approval queues, ledgers, and audit views.
4. Keep dense records in searchable, sortable tables with clear state badges and responsive horizontal overflow.
5. Keep one primary action per work area. Secondary actions use outline or quiet treatment.

The dashboard is the immersive control tower. Detail and work screens use the same navy/teal geometry in a more restrained frame so dense tasks remain easy to scan.

## Interaction and accessibility

- Preserve existing role-based access and use only real API-backed counts.
- Keep keyboard focus visible and maintain semantic headings, table headers, labels, and button names.
- Use motion for orientation and response, not decoration that distracts from work. Respect `prefers-reduced-motion`.
- Do not use color alone for status; keep readable text in each status badge.
- Keep mobile layouts stacked, preserve touchable action sizes, and allow wide tables to scroll without shrinking data into unreadable text.
- Use SVG icon components from the existing icon set. Do not use emoji as interface icons.

## Avoid

- Generic white-page/white-card layouts with no page hierarchy.
- Heavy gradients or glass effects behind tables, forms, or long text.
- Fake live maps, fabricated shipment movement, or unsupported KPI claims.
- Unlabeled icon-only controls, low-contrast muted text, and layout-shifting hover effects.
