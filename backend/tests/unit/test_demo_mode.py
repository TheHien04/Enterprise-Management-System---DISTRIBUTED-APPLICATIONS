import pytest
from udpt_common.demo_mode import require_demo_mode
from udpt_common.exceptions import ForbiddenError


def test_mock_operations_require_explicit_demo_mode():
    with pytest.raises(ForbiddenError, match="DEMO_MODE=true"):
        require_demo_mode(False, "Mock e-sign completion")

    require_demo_mode(True, "Mock e-sign completion")
