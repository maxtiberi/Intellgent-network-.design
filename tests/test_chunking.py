from conftest import sec

from sros_agent.kb.chunking import chunk_sections


def test_short_section_single_chunk():
    c = chunk_sections([sec(text="x" * 100, number="2.3")])
    assert len(c) == 1 and c[0].chunk_id == "g:2.3:0"


def test_long_section_split_with_overlap():
    c = chunk_sections([sec(text="word " * 3000)], max_chars=6000, overlap=500)
    assert len(c) == 3 and all(len(x.text) <= 6000 for x in c)
    assert c[0].text[-400:] in c[1].text
    assert c[0].title == c[1].title


def test_no_number_uses_page_in_id():
    assert chunk_sections([sec(number=None, page=7)])[0].chunk_id == "g:p7:0"


def test_unnumbered_sections_on_same_page_get_unique_ids():
    c = chunk_sections([sec(number=None, page=1, title="Notices"), sec(number=None, page=1, title="Customer support")])
    assert len({x.chunk_id for x in c}) == 2
