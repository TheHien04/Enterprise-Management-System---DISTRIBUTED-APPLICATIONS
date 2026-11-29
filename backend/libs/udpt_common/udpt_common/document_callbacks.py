import httpx

from udpt_common.internal_auth import signed_internal_headers


async def notify_document_status(
    *,
    document_type: str,
    document_id: str,
    workflow_status: str,
    service_urls: dict[str, str],
) -> None:
    """Notify owning service when workflow reaches a terminal/intermediate state (APR-05)."""
    base_url = service_urls.get(document_type)
    if not base_url:
        raise ValueError(f"No owning service configured for document type {document_type}")
    payload = {
        "document_type": document_type,
        "document_id": document_id,
        "workflow_status": workflow_status,
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            f"{base_url}/api/v1/internal/workflow-status",
            json=payload,
            headers=signed_internal_headers(
                "workflow-service",
                method="POST",
                path="/api/v1/internal/workflow-status",
                json_body=payload,
            ),
        )
        response.raise_for_status()
