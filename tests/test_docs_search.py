import pytest

from sros_agent.kb.docs import get_section, search_docs
from sros_agent.kb.embed import EmbedderUnavailable, FakeEmbedder


def test_hybrid_finds_ti_lfa(docs_db):
    hits = search_docs(docs_db, FakeEmbedder(), "ti-lfa backup path labels")
    assert hits[0].title == "TI-LFA" and hits[0].mode == "hybrid"


def test_guide_filter(docs_db):
    hits = search_docs(docs_db, FakeEmbedder(), "route", guide="l3-services")
    assert hits and {h.guide_id for h in hits} == {"l3-services"}


def test_fallback_when_embedder_down(docs_db):
    class Down(FakeEmbedder):
        def embed_query(self, text):
            raise EmbedderUnavailable("ollama down")

    hits = search_docs(docs_db, Down(), "ti-lfa")
    assert hits and all(h.mode == "fts-only" for h in hits)


@pytest.mark.parametrize("q", ['"Base"', "sr-te-lsp (TE)", "10.0.0.1", ""])
def test_odd_queries_do_not_raise(docs_db, q):
    search_docs(docs_db, FakeEmbedder(), q)


def test_get_section_roundtrip(docs_db):
    cid = search_docs(docs_db, FakeEmbedder(), "ti-lfa")[0].chunk_id
    assert "max-sr-frr-labels" in get_section(docs_db, cid)["text"]
    assert get_section(docs_db, "nope") is None


def test_get_section_returns_whole_split_section(tmp_path):
    from conftest import sec

    from sros_agent.kb.chunking import chunk_sections
    from sros_agent.kb.db import create_schema, open_db
    from sros_agent.kb.docs import insert_chunks

    conn = open_db(tmp_path / "long.sqlite")
    create_schema(conn)
    text = " ".join(f"word{i}" for i in range(3000))
    chunks = chunk_sections([sec(text=text, number="5.1", title="Configuring LDP")])
    assert len(chunks) > 1
    insert_chunks(conn, chunks, FakeEmbedder())
    out = get_section(conn, chunks[1].chunk_id)
    assert out["text"] == text and out["chunk_count"] == len(chunks)


def test_insert_is_all_or_nothing_when_embedding_fails(tmp_path, three_sections):
    from sros_agent.kb.chunking import chunk_sections
    from sros_agent.kb.db import create_schema, open_db
    from sros_agent.kb.docs import insert_chunks

    class FailSecond(FakeEmbedder):
        calls = 0

        def embed_documents(self, texts):
            FailSecond.calls += 1
            if FailSecond.calls == 2:
                raise EmbedderUnavailable("ollama died")
            return super().embed_documents(texts)

    conn = open_db(tmp_path / "x.sqlite")
    create_schema(conn)
    with pytest.raises(EmbedderUnavailable):
        insert_chunks(conn, chunk_sections(three_sections), FailSecond(), batch_size=1)
    assert conn.execute("SELECT count(*) FROM doc_chunks").fetchone()[0] == 0
