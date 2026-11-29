"""FedEx Advanced Integrated Visibility request signature verification."""

import base64
import hashlib
import hmac


def verify_fedex_signature(raw_body: bytes, supplied_signature: str, security_token: str) -> bool:
    if not raw_body or not supplied_signature or not security_token:
        return False
    expected = base64.b64encode(
        hmac.new(security_token.encode("utf-8"), raw_body, hashlib.sha256).digest()
    ).decode("ascii")
    return hmac.compare_digest(expected, supplied_signature.strip())
