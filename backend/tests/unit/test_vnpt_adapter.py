import importlib.util
import sys
from pathlib import Path

import pytest
from pydantic import SecretStr
from udpt_common.exceptions import ServiceUnavailableError

ROOT = Path(__file__).resolve().parents[3]
ADAPTER_PATH = ROOT / "backend/services/esign-service/app/providers/vnpt_econtract.py"
spec = importlib.util.spec_from_file_location("vnpt_econtract_adapter", ADAPTER_PATH)
adapter_module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = adapter_module
spec.loader.exec_module(adapter_module)
VNPTEContractAdapter = adapter_module.VNPTEContractAdapter


class Settings:
    vnpt_econtract_base_url = ""
    vnpt_client_id = ""
    vnpt_client_secret = SecretStr("")
    vnpt_customer_account_id = ""
    vnpt_callback_key = SecretStr("")
    vnpt_callback_secret = SecretStr("")


def test_vnpt_adapter_lists_missing_keys_without_exposing_secret_values():
    adapter = VNPTEContractAdapter(Settings())
    assert adapter.missing_configuration() == [
        "VNPT_ECONTRACT_BASE_URL",
        "VNPT_CLIENT_ID",
        "VNPT_CLIENT_SECRET",
        "VNPT_CUSTOMER_ACCOUNT_ID",
        "VNPT_CALLBACK_KEY",
        "VNPT_CALLBACK_SECRET",
    ]
    with pytest.raises(ServiceUnavailableError, match="integration test account"):
        adapter.assert_ready()


def test_vnpt_adapter_never_reports_ready_before_tenant_workflow_is_validated():
    class ConfiguredSettings(Settings):
        vnpt_econtract_base_url = "https://test.example.invalid"
        vnpt_client_id = "test-client-id"
        vnpt_client_secret = SecretStr("secret-value")
        vnpt_customer_account_id = "test-account-id"
        vnpt_callback_key = SecretStr("callback-key")
        vnpt_callback_secret = SecretStr("callback-secret")

    with pytest.raises(ServiceUnavailableError, match="has not been validated") as error:
        VNPTEContractAdapter(ConfiguredSettings()).assert_ready()
    assert "secret-value" not in str(error.value)
