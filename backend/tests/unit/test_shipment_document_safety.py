import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from udpt_common.exceptions import ServiceUnavailableError, ValidationError

ROOT = Path(__file__).resolve().parents[3]
OPERATION_SERVICE = ROOT / "backend/services/operation-service"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


uploads = load_module(
    "shipment_upload_safety_under_test", OPERATION_SERVICE / "app/core/uploads.py"
)
reconciler = load_module(
    "shipment_document_reconciler_under_test",
    OPERATION_SERVICE / "scripts/reconcile_shipment_documents.py",
)


class FakeClamSocket:
    def __init__(self, response: bytes):
        self.response = response
        self.sent: list[bytes] = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def settimeout(self, _timeout):
        return None

    def sendall(self, value: bytes):
        self.sent.append(value)

    def recv(self, _size: int) -> bytes:
        response, self.response = self.response, b""
        return response


def test_scanner_streams_file_and_accepts_clean_result(monkeypatch):
    scanner = FakeClamSocket(b"stream: OK\0")
    monkeypatch.setattr(uploads.socket, "create_connection", lambda *_args, **_kwargs: scanner)
    content = b"%PDF-1.7\n" + b"safe" * 100

    uploads.scan_shipment_document(content, host="clamav")

    assert scanner.sent[0] == b"zINSTREAM\0"
    assert scanner.sent[-1] == b"\0\0\0\0"
    assert b"".join(scanner.sent[2:-1]) == content


def test_scanner_rejects_infected_files_without_echoing_signature(monkeypatch):
    scanner = FakeClamSocket(b"stream: Eicar-Test-Signature FOUND\0")
    monkeypatch.setattr(uploads.socket, "create_connection", lambda *_args, **_kwargs: scanner)

    with pytest.raises(ValidationError, match="rejected by malware scanner") as error:
        uploads.scan_shipment_document(b"%PDF-1.7", host="clamav")
    assert "Eicar" not in str(error.value)


def test_scanner_fails_closed_when_unconfigured_or_unavailable(monkeypatch):
    with pytest.raises(ServiceUnavailableError, match="not configured"):
        uploads.scan_shipment_document(b"%PDF-1.7", host="")

    def fail_connection(*_args, **_kwargs):
        raise TimeoutError("test timeout")

    monkeypatch.setattr(uploads.socket, "create_connection", fail_connection)
    with pytest.raises(ServiceUnavailableError, match="unavailable"):
        uploads.scan_shipment_document(b"%PDF-1.7", host="clamav")


def test_orphan_reconciler_requires_unreferenced_objects_to_pass_age_grace():
    now = datetime(2026, 12, 6, tzinfo=UTC)
    objects = [
        SimpleNamespace(object_name="referenced.pdf", last_modified=now - timedelta(days=3)),
        SimpleNamespace(object_name="old-orphan.pdf", last_modified=now - timedelta(days=3)),
        SimpleNamespace(object_name="new-orphan.pdf", last_modified=now - timedelta(hours=2)),
        SimpleNamespace(object_name="unknown-time.pdf", last_modified=None),
    ]

    assert reconciler.orphan_candidates(objects, {"referenced.pdf"}, now - timedelta(hours=48)) == [
        "old-orphan.pdf"
    ]
