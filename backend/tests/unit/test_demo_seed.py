import pytest
from udpt_common.demo_seed import run_demo_seeders


@pytest.mark.asyncio
async def test_demo_seeders_are_skipped_when_demo_mode_is_disabled():
    called = []

    async def seed(_session):
        called.append("seed")

    result = await run_demo_seeders(False, object(), seed)

    assert result is False
    assert called == []


@pytest.mark.asyncio
async def test_demo_seeders_run_in_order_when_demo_mode_is_enabled():
    called = []
    session = object()

    async def first(seed_session):
        assert seed_session is session
        called.append("first")

    async def second(seed_session):
        assert seed_session is session
        called.append("second")

    result = await run_demo_seeders(True, session, first, second)

    assert result is True
    assert called == ["first", "second"]
