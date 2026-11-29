# Logistics reference data

## UN/LOCODE locations

The application uses UNECE/UN-CEFACT UN/LOCODE **production release 2025-1** as a logistics-location reference for the coursework demo. The official publications page still identifies January 2025 as the production release and also publishes a continuously updated pre-release that may change before formal publication. This project pins the production release for reproducibility and should review the next production release before upgrading.

### License and reuse status

The dataset-specific reuse terms are **unconfirmed**. The [official publication page](https://unlocode.unece.org/publications/) footer says UN/CEFACT standards are available under CC BY 4.0, while the [UN/LOCODE site's general terms](https://unlocode.unece.org/terms/) restrict redistribution and derivative works for site materials unless a more specific rule applies. The 2025-1 archive included here has no separate license notice. This repository therefore does not claim that the location data or this transformed copy is CC BY 4.0; the MIT license at the repository root covers project software only. Keep the attribution below for academic evaluation, and obtain UNECE's written clarification before redistributing this data or using it in a commercial/production deployment.

- Raw source archive: `raw/unlocode_2025-1.zip`
- Normalized runtime file: `processed/logistics_locations.csv`
- Import metadata and checksums: `processed/logistics_locations.metadata.json`
- Reproducible transformation: `../scripts/prepare_logistics_data.py`
- Source archive SHA-256: `ad409fc7149b10f98d61190c34d9daf78b78bb8b31464cc66de1a89d09b01b5d`
- Prepared rows: 113,911 unique location codes across 248 country/territory codes

The transformation combines the three official CSV parts, splits the UN/LOCODE into country and location codes, merges duplicate aliases while retaining alternate names, converts valid degrees/minutes coordinates to decimal degrees, and retains locations with at least one transport function (maritime, rail, road, air, multimodal, or inland waterway). The API defaults to approved operational statuses only; records retained for reference with `RL`/`RN` status are excluded from normal selectable results.

The UN/LOCODE function positions follow the official data attributes documentation. In this project, searches can filter the numbered function positions; the full source function string remains available in each location record.

Attribution: **UN/LOCODE © UNECE / UN/CEFACT, production release 2025-1.** Adapted for the coursework demo; no endorsement by UNECE or UN/CEFACT is implied. Reuse terms remain unconfirmed; see the notice above.

## Transaction and demo data

The location codes and their source attributes come from the public dataset above. Customer records, contract terms, company names, prices, quantities, invoices, and user identities in `../config/seed_data.json` are synthetic course-demo fixtures. The fictional customer names have no tax identifiers and do not represent customer relationships, shipment activity, rates, or invoices observed in the real world. See [DEMO_DATA_GUIDE.md](DEMO_DATA_GUIDE.md) for a plain-language explanation of the codes, units, and sample bill.

The sample volumes associate fictional business activity with real location reference codes only to demonstrate route selection and aggregation. They are not sourced shipment records.

## Refreshing the normalized data

After replacing the raw archive with a new official release, update the release and source URL in the preparation script, run:

```sh
python3 scripts/prepare_logistics_data.py
```

Review record counts, checksums, status counts, and sample records in the metadata file before deploying the resulting CSV. A newer release should not silently replace the pinned classroom dataset.
