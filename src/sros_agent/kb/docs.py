"""Indicizzazione e ricerca dei chunk di documentazione."""

from __future__ import annotations

import sqlite3

from sqlite_vec import serialize_float32

from .chunking import Chunk
from .embed import Embedder


def insert_chunks(conn: sqlite3.Connection, chunks: list[Chunk], embedder: Embedder, batch_size: int = 32) -> int:
    count = 0
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        vectors = embedder.embed_documents([f"{c.title}\n{c.text}" for c in batch])
        with conn:
            for c, vec in zip(batch, vectors):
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
