from pathlib import Path

import httpx

from sros_agent.kb.doc_fetch import Guide, Manifest, fetch_guides, load_manifest

ROOT = Path(__file__).parent.parent

manifest_abcd = Manifest(
    release="25.10.r1",
    base_url="https://docs.example/pdf/",
    guides=[Guide(id=x, title=x.upper(), file=f"{x}.pdf") for x in "abcd"],
)


def _handler(request: httpx.Request) -> httpx.Response:
    name = request.url.path.rsplit("/", 1)[-1]
    if name == "a.pdf":
        return httpx.Response(200, content=b"%PDF-1.7 new", headers={"content-type": "application/pdf"})
    if name == "b.pdf":
        return httpx.Response(404)
    if name == "c.pdf":
        return httpx.Response(200, content=b"<html>login</html>", headers={"content-type": "text/html"})
    raise AssertionError(f"unexpected download {name}")


def test_fetch_report(tmp_path):
    (tmp_path / "d.pdf").write_bytes(b"%PDF-1.7 old")
    rep = fetch_guides(manifest_abcd, tmp_path, client=httpx.Client(transport=httpx.MockTransport(_handler)))
    assert rep.downloaded == ["a"] and rep.present == ["d"]
    assert sorted(rep.missing) == [("b", "404"), ("c", "not-pdf")]
    assert not (tmp_path / "c.pdf").exists()
    assert (tmp_path / "a.pdf").read_bytes() == b"%PDF-1.7 new"


def test_load_real_manifest():
    m = load_manifest(ROOT / "kb" / "manifests" / "25.10.r1.yaml")
    assert m.release == "25.10.r1" and len(m.guides) == 18
    assert m.base_url == "https://documentation.nokia.com/sr/25-10/7750-sr/pdf/"
    assert all(g.file.endswith("_25.10.R1.pdf") for g in m.guides)
