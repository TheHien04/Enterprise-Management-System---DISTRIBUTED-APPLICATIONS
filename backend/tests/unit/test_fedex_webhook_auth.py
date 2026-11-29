import base64
import hashlib
import hmac
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MODULE_PATH = ROOT / "backend/gateway/app/core/fedex_webhook_auth.py"
spec = importlib.util.spec_from_file_location("fedex_webhook_auth_under_test", MODULE_PATH)
fedex_webhook_auth = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = fedex_webhook_auth
spec.loader.exec_module(fedex_webhook_auth)


def test_fedex_signature_uses_raw_bytes_and_base64_hmac_sha256():
    body = b'{"scanEvent":{"eventCode":"DL"}}'
    token = "Abcdefghijklmnopqrstuvwxyz1234"
    signature = base64.b64encode(hmac.new(token.encode(), body, hashlib.sha256).digest()).decode()

    assert fedex_webhook_auth.verify_fedex_signature(body, signature, token)
    assert not fedex_webhook_auth.verify_fedex_signature(body + b" ", signature, token)
    assert not fedex_webhook_auth.verify_fedex_signature(body, signature + "x", token)
    assert not fedex_webhook_auth.verify_fedex_signature(body, signature, "")
