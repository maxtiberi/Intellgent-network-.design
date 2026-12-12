import json

import httpx
import pytest

from sros_agent.kb.embed import EmbedderUnavailable, FakeEmbedder, OllamaEmbedder


def test_ollama_prefixes_and_errors():
    seen = []

    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"embeddings": [[0.0] * 768]})

    e = OllamaEmbedder(client=httpx.Client(transport=httpx.MockTransport(handler)))
    e.embed_query("ti-lfa")
    e.embed_documents(["doc text"])
    assert seen[0]["input"] == ["search_query: ti-lfa"] and seen[0]["model"] == "nomic-embed-text"
    assert seen[1]["input"] == ["search_document: doc text"]

    def refuse(req):
        raise httpx.ConnectError("connection refused")

    down = OllamaEmbedder(client=httpx.Client(transport=httpx.MockTransport(refuse)))
    with pytest.raises(EmbedderUnavailable, match="ollama"):
        down.check()


def test_ollama_missing_model_is_unavailable():
    e = OllamaEmbedder(client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))))
    with pytest.raises(EmbedderUnavailable, match="ollama pull nomic-embed-text"):
        e.check()


def test_fake_embedder_similarity_tracks_word_overlap():
    f = FakeEmbedder()
    q = f.embed_query("ti-lfa backup")
    near, far = f.embed_documents(["ti-lfa backup path", "vprn route target"])
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    assert len(q) == 768 and dot(q, near) > dot(q, far)
