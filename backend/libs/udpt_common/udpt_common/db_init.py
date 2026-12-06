import re
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

_DOLLAR_QUOTE = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")


def _split_sql_statements(contents: str) -> list[str]:
    """Split migration SQL on semicolons outside strings, identifiers, and comments."""
    statements: list[str] = []
    start = 0
    index = 0
    state = "normal"
    block_depth = 0
    dollar_delimiter = ""
    escape_string = False

    while index < len(contents):
        if state == "line_comment":
            if contents[index] in "\r\n":
                state = "normal"
            index += 1
            continue

        if state == "block_comment":
            if contents.startswith("/*", index):
                block_depth += 1
                index += 2
            elif contents.startswith("*/", index):
                block_depth -= 1
                index += 2
                if block_depth == 0:
                    state = "normal"
            else:
                index += 1
            continue

        if state == "single_quote":
            if (escape_string and contents[index] == "\\") or contents.startswith("''", index):
                index += 2
            elif contents[index] == "'":
                state = "normal"
                index += 1
            else:
                index += 1
            continue

        if state == "double_quote":
            if contents.startswith('""', index):
                index += 2
            elif contents[index] == '"':
                state = "normal"
                index += 1
            else:
                index += 1
            continue

        if state == "dollar_quote":
            if contents.startswith(dollar_delimiter, index):
                index += len(dollar_delimiter)
                state = "normal"
            else:
                index += 1
            continue

        if contents.startswith("--", index):
            state = "line_comment"
            index += 2
            continue
        if contents.startswith("/*", index):
            state = "block_comment"
            block_depth = 1
            index += 2
            continue
        if contents[index] == "'":
            previous = contents[index - 1] if index > 0 else ""
            before_previous = contents[index - 2] if index > 1 else ""
            escape_string = previous in "eE" and not (
                before_previous.isalnum() or before_previous == "_"
            )
            state = "single_quote"
            index += 1
            continue
        if contents[index] == '"':
            state = "double_quote"
            index += 1
            continue
        if contents[index] == "$":
            match = _DOLLAR_QUOTE.match(contents, index)
            if match:
                dollar_delimiter = match.group(0)
                state = "dollar_quote"
                index = match.end()
                continue
        if contents[index] == ";":
            statement = contents[start:index].strip()
            if statement:
                statements.append(statement)
            start = index + 1
        index += 1

    trailing = contents[start:].strip()
    if trailing:
        statements.append(trailing)
    return statements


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
            for statement in _split_sql_statements(contents):
                await conn.execute(text(statement))
            await conn.execute(
                text("INSERT INTO schema_migrations (version) VALUES (:version)"),
                {"version": version},
            )
