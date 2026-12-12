import pytest

from sros_agent.kb.build import build_kb, main
from sros_agent.kb.commands import lookup_command
from sros_agent.kb.db import get_meta, open_db
from sros_agent.kb.docs import search_docs
from sros_agent.kb.embed import EmbedderUnavailable, FakeEmbedder


def test_build_end_to_end(kb_root):
    rep = build_kb("25.10.r1", kb_root, FakeEmbedder())
    assert rep.yang_nodes > 10 and rep.guides_indexed == ["mpls"] and rep.guides_missing == ["unicast-routing"]
    conn = open_db(kb_root / "kb/sros-25.10.r1.sqlite")
    assert get_meta(conn)["release"] == "25.10.r1" and get_meta(conn)["embed_model"] == FakeEmbedder().model
    assert lookup_command(conn, "ti-lfa labels")[0].name == "max-sr-frr-labels"
    assert search_docs(conn, FakeEmbedder(), "ti-lfa")[0].guide_id == "mpls"


def test_rebuild_is_atomic_and_uses_cache(kb_root):
    build_kb("25.10.r1", kb_root, FakeEmbedder())
    reader = open_db(kb_root / "kb/sros-25.10.r1.sqlite")
    build_kb("25.10.r1", kb_root, FakeEmbedder())
    assert reader.execute("SELECT count(*) FROM yang_nodes").fetchone()[0] > 10
    assert any((kb_root / "kb/sources/sections/25.10.r1").glob("*.json"))


def test_build_fails_fast_when_ollama_down(kb_root):
    class Down(FakeEmbedder):
        def check(self):
            raise EmbedderUnavailable("ollama down")

    with pytest.raises(EmbedderUnavailable):
        build_kb("25.10.r1", kb_root, Down())
    assert not (kb_root / "kb/sros-25.10.r1.sqlite").exists()


def test_skip_docs_needs_no_embedder(kb_root):
    assert build_kb("25.10.r1", kb_root, None, skip_docs=True).chunks == 0


def test_cli_build_skip_docs(kb_root, capsys):
    assert main(["build", "--release", "25.10.r1", "--root", str(kb_root), "--skip-docs"]) == 0
    assert "yang" in capsys.readouterr().out.lower()


def test_one_broken_guide_does_not_abort_build(kb_root, capsys):
    (kb_root / "kb/sources/pdf/25.10.r1/Unicast_Routing_Protocols_Guide_25.10.R1.pdf").write_bytes(b"%PDF-1.7 garbage")
    rep = build_kb("25.10.r1", kb_root, FakeEmbedder())
    assert rep.guides_indexed == ["mpls"]
    assert [g for g, _ in rep.guides_failed] == ["unicast-routing"]
    assert (kb_root / "kb/sros-25.10.r1.sqlite").exists()
    err = capsys.readouterr().err
    assert "mpls" in err and "unicast-routing" in err
