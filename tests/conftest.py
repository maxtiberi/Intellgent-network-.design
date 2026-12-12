from pathlib import Path

import pytest

from sros_agent.kb.db import create_schema, insert_yang_nodes, open_db
from sros_agent.kb.yang_tree import iter_nodes

FIXTURES = Path(__file__).parent / "fixtures"
YANG_FIXTURE = FIXTURES / "yang"


HEADER = "SPACER TEXT"
FOOTER = "© 2025 Nokia. Use subject to Terms available at: www.nokia.com/terms."
SAMPLE_PAGES = [
    ["1 Getting started", "Intro text alpha.", "1.1 About this guide", "This guide describes MD-CLI."],
    ["2 IS-IS", "IS-IS overview beta."],
    ["2.3 TI-LFA", "Use max-sr-frr-labels to limit the backup path."],
]
SAMPLE_TOC = [[1, "1 Getting started", 1], [2, "1.1 About this guide", 1], [1, "2 IS-IS", 2], [2, "2.3 TI-LFA", 3]]


def make_pdf(path: Path, pages: list[list[str]], toc: list | None) -> Path:
    import pymupdf

    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        page.insert_text((72, 40), HEADER, fontsize=9)
        y = 100
        for line in lines:
            page.insert_text((72, y), line, fontsize=11)
            y += 24
        page.insert_text((72, 800), FOOTER, fontsize=8)
    if toc:
        doc.set_toc(toc)
    doc.save(path)
    return path


@pytest.fixture
def sample_pdf(tmp_path):
    return make_pdf(tmp_path / "sample.pdf", SAMPLE_PAGES, SAMPLE_TOC)


@pytest.fixture
def sample_pdf_no_toc(tmp_path):
    return make_pdf(tmp_path / "sample-notoc.pdf", SAMPLE_PAGES, None)


def sec(text="Some text.", number="2.3", page=1, title="TI-LFA", guide_id="g", guide_title="Guide"):
    from sros_agent.kb.pdf_extract import Section

    return Section(guide_id, guide_title, number, title, page, page, text)


@pytest.fixture
def three_sections():
    return [
        sec("IS-IS levels and adjacency formation.", "2.1", 10, "IS-IS levels"),
        sec("Configure ti-lfa with max-sr-frr-labels to bound the backup path.", "2.3", 12, "TI-LFA"),
        sec("Route distinguisher and route target for VPRN services.", "4.1", 40, "VPRN basics"),
    ]


@pytest.fixture
def docs_db(tmp_path):
    from sros_agent.kb.chunking import chunk_sections
    from sros_agent.kb.docs import insert_chunks
    from sros_agent.kb.embed import FakeEmbedder

    conn = open_db(tmp_path / "docs.sqlite")
    create_schema(conn)
    sections = [
        sec("Configure ti-lfa with max-sr-frr-labels to bound the backup path.", "2.3", 12, "TI-LFA",
            "unicast-routing", "Unicast Routing Protocols Guide"),
        sec("IS-IS level 1 and level 2 adjacencies and route leaking.", "2.1", 10, "IS-IS levels",
            "unicast-routing", "Unicast Routing Protocols Guide"),
        sec("Each VPRN needs a route distinguisher and route targets for route import.", "4.1", 40,
            "VPRN route distinguisher", "l3-services", "Layer 3 Services Guide"),
    ]
    insert_chunks(conn, chunk_sections(sections), FakeEmbedder())
    yield conn
    conn.close()


@pytest.fixture
def kb_root(tmp_path):
    import shutil

    root = tmp_path / "root"
    yang_target = root / "kb/sources/yang/25.10.r1/YANG/nokia-combined"
    yang_target.mkdir(parents=True)
    shutil.copy(YANG_FIXTURE / "YANG/nokia-combined/nokia-conf.yang", yang_target / "nokia-conf.yang")
    pdf_dir = root / "kb/sources/pdf/25.10.r1"
    pdf_dir.mkdir(parents=True)
    make_pdf(pdf_dir / "MPLS_Guide_25.10.R1.pdf", SAMPLE_PAGES, SAMPLE_TOC)
    manifest = root / "kb/manifests/25.10.r1.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        "release: 25.10.r1\nbase_url: https://docs.example/\nguides:\n"
        "  - {id: mpls, title: MPLS Guide, file: MPLS_Guide_25.10.R1.pdf}\n"
        "  - {id: unicast-routing, title: Unicast Routing Protocols Guide, file: Unicast_Routing_Protocols_Guide_25.10.R1.pdf}\n"
    )
    return root


@pytest.fixture
def built_kb(kb_root):
    from sros_agent.kb.build import build_kb
    from sros_agent.kb.embed import FakeEmbedder

    build_kb("25.10.r1", kb_root, FakeEmbedder())
    return kb_root / "kb/sros-25.10.r1.sqlite"


async def call(server, name: str, args: dict):
    import json

    result = await server.call_tool(name, args)
    assert not result.is_error, result.content
    return json.loads(result.content[0].text)


@pytest.fixture
def mini_db(tmp_path):
    conn = open_db(tmp_path / "mini.sqlite")
    create_schema(conn)
    insert_yang_nodes(
        conn, iter_nodes(YANG_FIXTURE / "YANG" / "nokia-combined" / "nokia-conf.yang", [YANG_FIXTURE / "YANG"])
    )
    yield conn
    conn.close()
