from sros_agent.kb.pdf_extract import extract_sections


def test_sections_follow_toc(sample_pdf):
    s = {x.title: x for x in extract_sections(sample_pdf, "g", "Guide")}
    assert list(s) == ["Getting started", "About this guide", "IS-IS", "TI-LFA"]
    assert s["TI-LFA"].section_number == "2.3" and s["TI-LFA"].page_start == 3
    assert "alpha" in s["Getting started"].text and "describes MD-CLI" not in s["Getting started"].text
    assert "describes MD-CLI" in s["About this guide"].text
    assert "max-sr-frr-labels" in s["TI-LFA"].text


def test_boilerplate_removed(sample_pdf):
    for x in extract_sections(sample_pdf, "g", "Guide"):
        assert "SPACER TEXT" not in x.text and "Use subject to Terms" not in x.text


def test_no_toc_falls_back_to_pages(sample_pdf_no_toc):
    s = extract_sections(sample_pdf_no_toc, "g", "Guide")
    assert [x.title for x in s] == ["Page 1", "Page 2", "Page 3"] and s[0].section_number is None
