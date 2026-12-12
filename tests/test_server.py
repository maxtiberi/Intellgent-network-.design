import pytest
from conftest import call

from sros_agent.kb.config import KbError
from sros_agent.kb.embed import FakeEmbedder
from sros_agent.server import create_server


async def test_tools_listed(built_kb):
    names = {t.name for t in await create_server(built_kb, FakeEmbedder()).list_tools()}
    assert names == {"kb_info", "search_docs", "get_section", "lookup_command", "list_children"}


async def test_kb_info_reports_release(built_kb):
    out = await call(create_server(built_kb, FakeEmbedder()), "kb_info", {})
    assert out["release"] == "25.10.r1" and out["yang_nodes"] > 10
    assert out["guides"] == ["mpls"] and out["doc_chunks"] >= 1


async def test_list_children_with_bad_token(built_kb):
    out = await call(
        create_server(built_kb, FakeEmbedder()),
        "list_children",
        {"path": 'configure router "Base" isis 0 loopfree-alternat'},
    )
    assert out["resolved"] == "configure router isis" and out["bad_token"] == "loopfree-alternat"
    assert "loopfree-alternate" in [c["name"] for c in out["children"]]


async def test_search_lookup_and_section(built_kb):
    server = create_server(built_kb, FakeEmbedder())
    docs = await call(server, "search_docs", {"query": "ti-lfa"})
    assert docs["results"][0]["guide_id"] == "mpls"
    section = await call(server, "get_section", {"chunk_id": docs["results"][0]["chunk_id"]})
    assert "max-sr-frr-labels" in section["text"]
    cmds = await call(server, "lookup_command", {"query": "ti-lfa labels"})
    assert cmds["results"][0]["name"] == "max-sr-frr-labels"
    assert (await call(server, "get_section", {"chunk_id": "nope"})) == {"error": "not found"}


def test_missing_db_gives_clear_error(tmp_path):
    with pytest.raises(KbError, match="make kb"):
        create_server(tmp_path / "none.sqlite", None)


async def test_lookup_command_reports_bad_token(built_kb):
    out = await call(create_server(built_kb, FakeEmbedder()), "lookup_command",
                     {"query": 'configure router "Base" isis 0 loopfree-alternat'})
    assert out["resolved"] == "configure router isis" and out["bad_token"] == "loopfree-alternat"
