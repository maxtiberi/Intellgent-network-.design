import pytest

from sros_agent.kb.config import KbError
from sros_agent.kb.db import create_schema, fts_query, get_meta, open_db, set_meta


def test_open_db_without_extension_support_raises(monkeypatch, tmp_path):
    # simula un Python senza enable_load_extension (i tipi built-in non si possono patchare)
    monkeypatch.setattr("sros_agent.kb.db._supports_extensions", lambda conn: False)
    with pytest.raises(KbError, match="uv"):
        open_db(tmp_path / "x.sqlite")


def test_meta_roundtrip(tmp_path):
    conn = open_db(tmp_path / "x.sqlite")
    create_schema(conn)
    set_meta(conn, release="25.10.r1")
    assert get_meta(conn)["release"] == "25.10.r1"


@pytest.mark.parametrize("q", ['"Base"', "ti-lfa", "sr-te-lsp (TE)", "10.0.0.1", "AND OR NOT", ""])
def test_fts_query_never_breaks_match(mini_db, q):
    expr = fts_query(q, "or")
    if expr:
        mini_db.execute("SELECT rowid FROM yang_fts WHERE yang_fts MATCH ?", (expr,)).fetchall()
