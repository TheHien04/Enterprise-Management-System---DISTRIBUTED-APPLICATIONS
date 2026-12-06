import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("UDPT_CLAMAV_INTEGRATION") != "true",
    reason="requires the optional local ClamAV profile",
)
async def test_shipment_document_upload_scans_stores_and_downloads(http_client, ops01_headers):
    now = datetime.now(UTC)
    suffix = uuid4().hex[:12].upper()
    shipment_response = await http_client.post(
        "/api/v1/operations/shipments",
        headers=ops01_headers,
        json={
            "shipment_reference": f"SHP-DOC-{suffix}",
            "carrier_name": "Local ClamAV Test",
            "tracking_reference": f"DOC-{suffix}",
            "origin_location_code": "VNSGN",
            "destination_location_code": "VNHPH",
            "planned_departure_at": (now + timedelta(hours=1)).isoformat(),
            "planned_arrival_at": (now + timedelta(days=1)).isoformat(),
        },
    )
    assert shipment_response.status_code == 200, shipment_response.text
    shipment = shipment_response.json()["data"]
    pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"

    uploaded = await http_client.post(
        f"/api/v1/operations/shipments/{shipment['id']}/documents",
        headers=ops01_headers,
        data={"document_type": "BILL_OF_LADING"},
        files={"file": ("bill-of-lading.pdf", pdf, "application/pdf")},
    )
    assert uploaded.status_code == 200, uploaded.text
    document = uploaded.json()["data"]

    downloaded = await http_client.get(
        f"/api/v1/operations/shipments/documents/{document['id']}/download",
        headers=ops01_headers,
    )
    assert downloaded.status_code == 200
    assert downloaded.content == pdf
    assert downloaded.headers["cache-control"] == "private, no-store"
    assert downloaded.headers["x-content-type-options"] == "nosniff"

    listed = await http_client.get(
        "/api/v1/operations/shipments/documents",
        headers=ops01_headers,
        params={"shipment_id": shipment["id"]},
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["data"]] == [document["id"]]
