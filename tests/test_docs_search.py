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
