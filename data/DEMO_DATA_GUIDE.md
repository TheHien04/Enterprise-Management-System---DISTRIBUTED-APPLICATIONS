# Demo data, in plain English

This guide explains the sample records in `../config/seed_data.json`. The customer names, agreements, quantities, rates, and bills are fictional training data. The location names and five-character location codes come from the separate UN/LOCODE reference dataset described in [README.md](README.md).

## One example from start to bill

The sample customer **Northstar Freight Systems** (`KH0001`) has a fictional service agreement **HD2026001**, valid from 1 July through 31 December 2026. The agreement has a VND 12 billion ceiling; that is a demo contract value, not a bill or a measured revenue figure.

For **August 2026** (`2026-08`), Operations records these services:

| Service | Quantity | Contract rate | Line amount |
| --- | ---: | ---: | ---: |
| Handle 20-foot containers (`DV001`) | 20 containers | VND 350,000 / container | VND 7,000,000 |
| Handle 40-foot containers (`DV002`) | 10 containers | VND 550,000 / container | VND 5,500,000 |
| Warehouse storage (`DV003`) | 175 days | VND 120,000 / day | VND 21,000,000 |
| Domestic transport (`DV004`) | 6 trips | VND 2,500,000 / trip | VND 15,000,000 |
| Cargo inspection (`DV005`) | 25 shipments | VND 80,000 / shipment | VND 2,000,000 |

The sample bill before tax is **VND 50,500,000**. The demo tax rate is 0%, so its sample total is also VND 50,500,000. Each line amount is `quantity × unit rate`.

The quantities have different units. For example, **20 containers + 175 storage days is not a meaningful total of 195 logistics units**. The app should show each quantity with its service and unit; month-to-month overview charts count records instead of adding unlike quantities.

## Codes you may see

| Example | Meaning |
| --- | --- |
| `KH0001` | Internal sample customer reference |
| `HD2026001` | Internal sample contract reference |
| `DV003` | Service code for warehouse storage; the unit is a day |
| `2026-08` | August 2026 billing period |
| `VNSGN` | UN/LOCODE for Ho Chi Minh City |
| `VNHPH` | UN/LOCODE for Haiphong |

For the sample transport service, `VNSGN → VNHPH` means **Ho Chi Minh City to Haiphong**. The code identifies a location; it is not a shipment ID or a GPS coordinate.

## What is real and what is a demo

- `data/processed/logistics_locations.csv` is a normalized location reference copied from UN/LOCODE release 2025-1. It helps the app look up and validate location codes; it does not contain this project's shipment activity.
- Customer companies, contract terms, service quantities, price lists, billing examples, and demo identities are synthetic. They must not be presented as real company activity.
- Shipment visibility does not start with seeded live carrier tracking. A shipment and its milestones are entered by Operations or received through a connector that is separately configured.
- The data reuse terms for this UN/LOCODE archive are not confirmed. See [README.md](README.md) before redistributing the location files.

## File layout

- `../config/seed_data.json` — synthetic records loaded by backend services for the coursework demo.
- `../backend/tests/fixtures/scenarios.json` — acceptance-test scenarios; these are test references, not business records loaded into the app.
- `raw/` and `processed/` — source and normalized location-reference data.
