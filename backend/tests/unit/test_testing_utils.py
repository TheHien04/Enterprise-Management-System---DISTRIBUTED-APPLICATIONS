from __future__ import annotations

import pytest

from backend.tests.testing_utils import skip_or_fail


def test_skip_or_fail_skips_when_running_locally(monkeypatch):
    monkeypatch.delenv("UDPT_REQUIRE_INTEGRATION", raising=False)

    with pytest.raises(pytest.skip.Exception, match="gateway unavailable"):
        skip_or_fail("gateway unavailable")


def test_skip_or_fail_fails_when_ci_requires_integration_coverage(monkeypatch):
    monkeypatch.setenv("UDPT_REQUIRE_INTEGRATION", "true")

    with pytest.raises(pytest.fail.Exception, match="gateway unavailable"):
        skip_or_fail("gateway unavailable")
