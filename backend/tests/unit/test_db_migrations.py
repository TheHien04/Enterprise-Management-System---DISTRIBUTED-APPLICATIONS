from udpt_common.db_init import _split_sql_statements


def test_sql_splitter_ignores_semicolons_in_comments_and_quoted_values():
    source = """-- A comment; must stay attached to the first statement
CREATE TABLE sample (value TEXT DEFAULT 'one; two');
/* A block comment; with a nested /* block; */ still here */
INSERT INTO sample (value) VALUES ($body$semi;colon$body$);
SELECT E'escaped\\';still one literal';
"""

    statements = _split_sql_statements(source)

    assert len(statements) == 3
    assert statements[0].startswith("-- A comment; must stay attached")
    assert "DEFAULT 'one; two'" in statements[0]
    assert "nested /* block; */" in statements[1]
    assert "$body$semi;colon$body$" in statements[1]
    assert statements[2] == "SELECT E'escaped\\';still one literal'"
