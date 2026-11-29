from udpt_common.exceptions import ServiceUnavailableError


class VNPTEContractAdapter:
    """Fail-closed integration boundary for VNPT eContract.

    The VNPT API workflow requires account-specific configuration and must be
    validated against the registered test tenant before requests are enabled.
    This scaffold deliberately does not treat a local mock result as a VNPT
    signature or make undocumented requests.
    """

    def __init__(self, settings):
        self.settings = settings

    def missing_configuration(self) -> list[str]:
        required = {
            "VNPT_ECONTRACT_BASE_URL": self.settings.vnpt_econtract_base_url,
            "VNPT_CLIENT_ID": self.settings.vnpt_client_id,
            "VNPT_CLIENT_SECRET": self.settings.vnpt_client_secret.get_secret_value(),
            "VNPT_CUSTOMER_ACCOUNT_ID": self.settings.vnpt_customer_account_id,
            "VNPT_CALLBACK_KEY": self.settings.vnpt_callback_key.get_secret_value(),
            "VNPT_CALLBACK_SECRET": self.settings.vnpt_callback_secret.get_secret_value(),
        }
        return [name for name, value in required.items() if not value]

    def assert_ready(self) -> None:
        missing = self.missing_configuration()
        if missing:
            raise ServiceUnavailableError(
                "VNPT eContract is not configured; request an integration test account and set "
                + ", ".join(missing)
            )
        raise ServiceUnavailableError(
            "VNPT eContract credentials are configured, but the tenant-specific API workflow "
            "has not been validated and enabled"
        )
