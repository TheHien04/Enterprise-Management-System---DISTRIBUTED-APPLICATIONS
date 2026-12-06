import re
import socket
import struct
from pathlib import PurePosixPath

from udpt_common.exceptions import AppError, ServiceUnavailableError, ValidationError

MAX_SHIPMENT_DOCUMENT_BYTES = 10 * 1024 * 1024
CLAMAV_CHUNK_BYTES = 64 * 1024


def safe_shipment_pdf_filename(filename: str | None) -> str:
    basename = PurePosixPath((filename or "document.pdf").replace("\\", "/")).name
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", basename).strip(" .")
    if not safe.lower().endswith(".pdf"):
        raise ValidationError("Only PDF shipment documents are supported")
    stem = safe[:-4].strip(" .")[:120]
    if not stem:
        raise ValidationError("Document filename is invalid")
    return f"{stem}.pdf"


def validate_shipment_pdf(filename: str | None, content_type: str | None, content: bytes) -> str:
    safe_name = safe_shipment_pdf_filename(filename)
    if len(content) > MAX_SHIPMENT_DOCUMENT_BYTES:
        raise AppError(
            "Document exceeds the 10 MiB limit",
            code="PAYLOAD_TOO_LARGE",
            status_code=413,
        )
    if not content:
        raise ValidationError("Document must not be empty")
    if (content_type or "").split(";", 1)[0].strip().lower() not in {
        "application/pdf",
        "application/octet-stream",
    }:
        raise ValidationError("Document content type must be PDF")
    if not content.startswith(b"%PDF-"):
        raise ValidationError("Document content is not a valid PDF")
    return safe_name


def scan_shipment_document(
    content: bytes,
    *,
    host: str,
    port: int = 3310,
    timeout_seconds: float = 15.0,
) -> None:
    """Stream a validated document to ClamAV and fail closed on scanner errors."""
    if not host.strip():
        raise ServiceUnavailableError("Document malware scanning is not configured")

    try:
        with socket.create_connection((host, port), timeout=timeout_seconds) as scanner:
            scanner.settimeout(timeout_seconds)
            scanner.sendall(b"zINSTREAM\0")
            for offset in range(0, len(content), CLAMAV_CHUNK_BYTES):
                chunk = content[offset : offset + CLAMAV_CHUNK_BYTES]
                scanner.sendall(struct.pack(">I", len(chunk)))
                scanner.sendall(chunk)
            scanner.sendall(b"\0\0\0\0")

            response = bytearray()
            while b"\0" not in response and len(response) < 4096:
                data = scanner.recv(1024)
                if not data:
                    break
                response.extend(data)
    except (OSError, TimeoutError) as exc:
        raise ServiceUnavailableError("Document malware scanner is unavailable") from exc

    result = bytes(response).split(b"\0", 1)[0].decode("utf-8", errors="replace")
    if result.endswith(" FOUND"):
        raise ValidationError("Document rejected by malware scanner")
    if not result.endswith(" OK"):
        raise ServiceUnavailableError("Document malware scanner returned an invalid response")
