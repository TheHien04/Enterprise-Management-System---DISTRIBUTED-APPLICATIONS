import re
from pathlib import PurePosixPath

from udpt_common.exceptions import AppError, ValidationError

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"application/pdf", "application/octet-stream"}


def safe_pdf_filename(filename: str | None) -> str:
    normalized = (filename or "contract.pdf").replace("\\", "/")
    basename = PurePosixPath(normalized).name
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", basename).strip(" .")
    if not safe or not safe.lower().endswith(".pdf"):
        raise ValidationError("Only PDF attachments are supported")
    stem = safe[:-4].strip(" .")[:120]
    if not stem:
        raise ValidationError("Attachment filename is invalid")
    return f"{stem}.pdf"


def validate_pdf_upload(filename: str | None, content_type: str | None, content: bytes) -> str:
    safe_name = safe_pdf_filename(filename)
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise AppError(
            "Attachment exceeds the 10 MiB limit", code="PAYLOAD_TOO_LARGE", status_code=413
        )
    if not content:
        raise ValidationError("Attachment must not be empty")
    if (content_type or "").split(";", 1)[0].strip().lower() not in ALLOWED_CONTENT_TYPES:
        raise ValidationError("Attachment content type must be application/pdf")
    if not content.startswith(b"%PDF-"):
        raise ValidationError("Attachment content is not a valid PDF document")
    return safe_name
