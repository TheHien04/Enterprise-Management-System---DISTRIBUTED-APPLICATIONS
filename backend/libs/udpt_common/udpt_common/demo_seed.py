"""Gate course fixture seeding behind the explicit demo-mode setting."""

from collections.abc import Awaitable, Callable
from typing import Any


async def run_demo_seeders(
    enabled: bool,
    session: Any,
    *seeders: Callable[[Any], Awaitable[None]],
) -> bool:
    """Run seed functions only when demo mode is enabled; return whether they ran."""
    if not enabled:
        return False
    for seeder in seeders:
        await seeder(session)
    return True
