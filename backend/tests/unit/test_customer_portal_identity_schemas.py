import importlib.util
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[3]
CONTRACT_SCHEMA_PATH = ROOT / "backend/services/contract-service/app/schemas/customer.py"
spec = importlib.util.spec_from_file_location(
    "customer_portal_schemas_under_test", CONTRACT_SCHEMA_PATH
)
schemas = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = schemas
spec.loader.exec_module(schemas)


def test_portal_identity_link_preserves_opaque_subject_and_normalizes_verification_record():
    payload = schemas.CustomerPortalAccountCreate(
        oidc_subject="issuer|customer 42",
        verification_note="  Case REF-2026-42  ",
    )

    assert payload.oidc_subject == "issuer|customer 42"
    assert payload.verification_note == "Case REF-2026-42"


@pytest.mark.parametrize(
    "payload",
    [
        {"oidc_subject": "   ", "verification_note": "Case REF-2026-42"},
        {"oidc_subject": "issuer|customer-42", "verification_note": "  short  "},
        {"oidc_subject": "x" * 129, "verification_note": "Case REF-2026-42"},
    ],
)
def test_portal_identity_link_rejects_blank_ambiguous_or_out_of_bounds_data(payload):
    with pytest.raises(ValidationError):
        schemas.CustomerPortalAccountCreate(**payload)


def test_internal_subject_resolution_preserves_subject_without_normalization():
    payload = schemas.PortalSubjectResolve(oidc_subject="subject with spaces")
    assert payload.oidc_subject == "subject with spaces"
