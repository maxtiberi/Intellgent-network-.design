from sros_agent.kb.chunking import chunk_sections
from sros_agent.kb.db import create_schema, open_db
from sros_agent.kb.docs import insert_chunks
from sros_agent.kb.embed import FakeEmbedder


def test_insert_chunks_fills_all_tables(tmp_path, three_sections):
    conn = open_db(tmp_path / "k.sqlite")
    create_schema(conn)
    n = insert_chunks(conn, chunk_sections(three_sections), FakeEmbedder())
    assert n == 3
    for t in ("doc_chunks", "doc_vec"):
        assert conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == 3
    assert conn.execute("SELECT count(*) FROM doc_fts WHERE doc_fts MATCH '\"ti-lfa\"'").fetchone()[0] >= 1
