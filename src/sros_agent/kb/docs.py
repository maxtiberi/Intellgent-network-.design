"""Indicizzazione e ricerca dei chunk di documentazione."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from sqlite_vec import serialize_float32

from .chunking import OVERLAP, Chunk
from .db import fts_query
from .embed import Embedder, EmbedderUnavailable

RRF_K = 60
_LIMITS = (50, 200, 1000)


@dataclass(frozen=True)
class DocHit:
    chunk_id: str
    guide_id: str
    guide_title: str
    section_number: str | None
    title: str
    page_start: int
    snippet: str
    score: float
    mode: str


def _fts_ids(conn: sqlite3.Connection, query: str, limit: int) -> list[int]:
    expr = fts_query(query, "or")
    if expr is None:
        return []
    rows = conn.execute(
        "SELECT rowid FROM doc_fts WHERE doc_fts MATCH ? ORDER BY bm25(doc_fts) LIMIT ?", (expr, limit)
    ).fetchall()
    return [r[0] for r in rows]


def _vec_ids(conn: sqlite3.Connection, vector: list[float], limit: int) -> list[int]:
    rows = conn.execute(
        "SELECT rowid FROM doc_vec WHERE embedding MATCH ? AND k = ? ORDER BY distance",
        (serialize_float32(vector), limit),
    ).fetchall()
    return [r[0] for r in rows]


def search_docs(
    conn: sqlite3.Connection, embedder: Embedder | None, query: str, guide: str | None = None, k: int = 8
) -> list[DocHit]:
    if not (query or "").strip():
        return []
    vector = None
    mode = "fts-only"
    if embedder is not None:
        try:
            vector = embedder.embed_query(query)
            mode = "hybrid"
        except EmbedderUnavailable:
            vector = None
    hits: list[DocHit] = []
    for limit in _LIMITS:
        scores: dict[int, float] = {}
        ranked_lists = [_fts_ids(conn, query, limit)]
        if vector is not None:
            ranked_lists.append(_vec_ids(conn, vector, limit))
        for ids in ranked_lists:
            for rank, rowid in enumerate(ids, start=1):
                scores[rowid] = scores.get(rowid, 0.0) + 1.0 / (RRF_K + rank)
        hits = []
        for rowid, score in sorted(scores.items(), key=lambda kv: kv[1], reverse=True):
            row = conn.execute("SELECT * FROM doc_chunks WHERE id = ?", (rowid,)).fetchone()
            if guide is not None and row["guide_id"] != guide:
                continue
            hits.append(
                DocHit(row["chunk_id"], row["guide_id"], row["guide_title"], row["section_number"],
                       row["title"], row["page_start"], row["text"][:400], score, mode)
            )
            if len(hits) == k:
                return hits
        if guide is None or len(scores) < limit:
            break
    return hits


def get_section(conn: sqlite3.Connection, chunk_id: str) -> dict | None:
    """Sezione completa a cui appartiene il chunk: ricompone tutti i chunk togliendo la sovrapposizione."""
    row = conn.execute("SELECT * FROM doc_chunks WHERE chunk_id = ?", (chunk_id,)).fetchone()
    if row is None:
        return None
    prefix = chunk_id.rsplit(":", 1)[0] + ":"
    rows = conn.execute(
        "SELECT chunk_id, text FROM doc_chunks WHERE substr(chunk_id, 1, ?) = ?", (len(prefix), prefix)
    ).fetchall()
    parts = sorted(rows, key=lambda r: int(r["chunk_id"].rsplit(":", 1)[1]))
    text = parts[0]["text"]
    for part in parts[1:]:
        piece = part["text"]
        tail = text[-OVERLAP:]
        text += piece[len(tail):] if piece.startswith(tail) else "\n" + piece
    out = dict(row)
    out.update(text=text, chunk_count=len(parts))
    return out


def insert_chunks(conn: sqlite3.Connection, chunks: list[Chunk], embedder: Embedder, batch_size: int = 32) -> int:
    """Calcola tutti gli embedding, poi inserisce in un'unica transazione (tutto o niente)."""
    vectors: list[list[float]] = []
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        vectors += embedder.embed_documents([f"{c.title}\n{c.text}" for c in batch])
    count = 0
    with conn:
        for c, vec in zip(chunks, vectors):
            cur = conn.execute(
                """INSERT INTO doc_chunks(chunk_id, guide_id, guide_title, section_number, title,
                       page_start, page_end, text) VALUES (?,?,?,?,?,?,?,?)""",
                (c.chunk_id, c.guide_id, c.guide_title, c.section_number, c.title,
                 c.page_start, c.page_end, c.text),
            )
            conn.execute(
                "INSERT INTO doc_fts(rowid, title, text) VALUES (?,?,?)", (cur.lastrowid, c.title, c.text)
            )
            conn.execute(
                "INSERT INTO doc_vec(rowid, embedding) VALUES (?, ?)", (cur.lastrowid, serialize_float32(vec))
            )
            count += 1
    return count
