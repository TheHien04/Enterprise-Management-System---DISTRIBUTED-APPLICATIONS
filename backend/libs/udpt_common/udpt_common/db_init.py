from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


async def run_versioned_migrations(
    engine: AsyncEngine,
    base,
    migrations_dir: str | Path,
) -> None:
    """Create the initial schema once, then apply ordered forward-only SQL migrations.

    The advisory lock serializes concurrent application starts that share a service database.
    Existing demo databases are safely baselined because metadata.create_all only creates missing
    tables; subsequent schema changes must be added as numbered SQL files.
    """
    directory = Path(migrations_dir)
    scripts = sorted(directory.glob("*.sql"))
    async with engine.begin() as conn:
        await conn.execute(text("SELECT pg_advisory_xact_lock(74125001)"))
        await conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version VARCHAR(255) PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW())"
            )
        )
        applied = set(
            (await conn.execute(text("SELECT version FROM schema_migrations"))).scalars().all()
        )
        if "0000_baseline" not in applied:
            await conn.run_sync(base.metadata.create_all)
            await conn.execute(
                text("INSERT INTO schema_migrations (version) VALUES ('0000_baseline')")
            )
        for script in scripts:
            version = script.stem
            if version in applied:
                continue
            contents = script.read_text(encoding="utf-8")
            for statement in contents.split(";"):
                if statement.strip():
                    await conn.execute(text(statement))
            await conn.execute(
                text("INSERT INTO schema_migrations (version) VALUES (:version)"),
                {"version": version},
            )
