from udpt_common.exceptions import ForbiddenError


def require_demo_mode(enabled: bool, operation: str) -> None:
    if not enabled:
        raise ForbiddenError(f"{operation} is available only when DEMO_MODE=true")
