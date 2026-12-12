"""Embedding locali: Ollama in produzione, FakeEmbedder per i test."""

from __future__ import annotations

import math
import re
import zlib
from typing import Protocol

import httpx

from .config import KbError

_WORD = re.compile(r"[a-z0-9][a-z0-9\-]*")


class EmbedderUnavailable(KbError):
    """Il servizio di embedding non è raggiungibile o il modello manca."""


class Embedder(Protocol):
    model: str
    dim: int

    def check(self) -> None: ...
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class OllamaEmbedder:
    def __init__(
        self,
        url: str = "http://localhost:11434",
        model: str = "nomic-embed-text",
        dim: int = 768,
        client: httpx.Client | None = None,
    ) -> None:
        self.url = url.rstrip("/")
        self.model = model
        self.dim = dim
        self.client = client or httpx.Client(timeout=300)

    def _embed(self, inputs: list[str]) -> list[list[float]]:
        try:
            resp = self.client.post(f"{self.url}/api/embed", json={"model": self.model, "input": inputs})
        except httpx.HTTPError as exc:
            raise EmbedderUnavailable(
                f"ollama non raggiungibile su {self.url} ({exc}): avvia Ollama e poi esegui "
                f"`ollama pull {self.model}`"
            ) from exc
        if resp.status_code == 404:
            raise EmbedderUnavailable(
                f"modello {self.model} non disponibile in ollama: esegui `ollama pull {self.model}`"
            )
        if resp.status_code != 200:
            raise EmbedderUnavailable(f"ollama ha risposto {resp.status_code}: {resp.text[:200]}")
        vectors = resp.json()["embeddings"]
        if any(len(v) != self.dim for v in vectors):
            raise KbError(f"il modello {self.model} non produce vettori di dimensione {self.dim}")
        return vectors

    def check(self) -> None:
        self._embed(["search_query: check"])

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed([f"search_document: {t}" for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"search_query: {text}"])[0]


class FakeEmbedder:
    """Embedder deterministico per i test: conteggi di token hashati, normalizzati."""

    model = "fake-hash"
    dim = 768

    def check(self) -> None:
        return None

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for word in _WORD.findall(text.lower()):
            v[zlib.crc32(word.encode()) % self.dim] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)
