"""Connessione SQLite, schema e inserimento dei nodi YANG."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable, Literal

import sqlite_vec

from .config import KbError
from .yang_tree import YangNode

TOKENIZER = "unicode61 tokenchars '-'"
_TOKEN_RE = re.compile(r"[A-Za-z0-9_.\-]+")


def _supports_extensions(conn: sqlite3.Connection) -> bool:
    try:
        conn.enable_load_extension(True)
        return True
    except (AttributeError, sqlite3.Error):
        return False


def open_db(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    if not _supports_extensions(conn):
        conn.close()
        raise KbError(
            "Questo Python non può caricare estensioni SQLite (serve per sqlite-vec): "
            "usa l'interprete gestito da uv (uv python install 3.12, poi uv sync)."
        )
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    conn.row_factory = sqlite3.Row
    return conn


def create_schema(conn: sqlite3.Connection, embed_dim: int = 768) -> None:
    conn.executescript(
        f"""
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS yang_nodes(
            id INTEGER PRIMARY KEY,
            schema_path TEXT UNIQUE, mdcli_path TEXT, yang_path TEXT, parent_schema_path TEXT,
            name TEXT, kind TEXT, is_key INTEGER, keys TEXT, type_name TEXT, base_type TEXT,
            range TEXT, enums TEXT, pattern TEXT, default_value TEXT, mandatory INTEGER,
            units TEXT, description TEXT, path_words TEXT, member_types TEXT, leafref_path TEXT);
        CREATE INDEX IF NOT EXISTS yang_parent ON yang_nodes(parent_schema_path);
        CREATE VIRTUAL TABLE IF NOT EXISTS yang_fts USING fts5(
            schema_path, path_words, description,
            content='yang_nodes', content_rowid='id', tokenize="{TOKENIZER}");
        CREATE TABLE IF NOT EXISTS doc_chunks(
            id INTEGER PRIMARY KEY, chunk_id TEXT UNIQUE, guide_id TEXT, guide_title TEXT,
            section_number TEXT, title TEXT, page_start INTEGER, page_end INTEGER, text TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS doc_fts USING fts5(
            title, text, content='doc_chunks', content_rowid='id', tokenize="{TOKENIZER}");
        CREATE VIRTUAL TABLE IF NOT EXISTS doc_vec USING vec0(embedding float[{int(embed_dim)}]);
        """
    )
    conn.commit()


def set_meta(conn: sqlite3.Connection, **values: str) -> None:
    conn.executemany("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", list(values.items()))
    conn.commit()


def get_meta(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}


def insert_yang_nodes(conn: sqlite3.Connection, nodes: Iterable[YangNode]) -> int:
    count = 0
    for n in nodes:
        cur = conn.execute(
            """INSERT INTO yang_nodes(schema_path, mdcli_path, yang_path, parent_schema_path, name, kind,
                   is_key, keys, type_name, base_type, range, enums, pattern, default_value, mandatory,
                   units, description, path_words, member_types, leafref_path)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                n.schema_path, n.mdcli_path, n.yang_path, n.parent_schema_path, n.name, n.kind,
                int(n.is_key), json.dumps(list(n.keys)), n.type_name, n.base_type, n.range,
                json.dumps(list(n.enums)), n.pattern, n.default, int(n.mandatory), n.units,
                n.description, n.schema_path.replace("-", " "),
                json.dumps(list(n.member_types)), n.leafref_path,
            ),
        )
        conn.execute(
            "INSERT INTO yang_fts(rowid, schema_path, path_words, description) VALUES (?,?,?,?)",
            (cur.lastrowid, n.schema_path, n.schema_path.replace("-", " "), n.description),
        )
        count += 1
    conn.commit()
    return count


def row_to_node(row: sqlite3.Row) -> YangNode:
    return YangNode(
        schema_path=row["schema_path"],
        mdcli_path=row["mdcli_path"],
        yang_path=row["yang_path"],
        parent_schema_path=row["parent_schema_path"],
        name=row["name"],
        kind=row["kind"],
        is_key=bool(row["is_key"]),
        keys=tuple(json.loads(row["keys"])),
        type_name=row["type_name"],
        base_type=row["base_type"],
        range=row["range"],
        enums=tuple(json.loads(row["enums"])),
        pattern=row["pattern"],
        default=row["default_value"],
        mandatory=bool(row["mandatory"]),
        units=row["units"],
        description=row["description"],
        member_types=tuple(json.loads(row["member_types"] or "[]")),
        leafref_path=row["leafref_path"],
    )


def fts_query(text: str, mode: Literal["and", "or"]) -> str | None:
    tokens = [t for t in _TOKEN_RE.findall(text or "") if t.strip("-.")]
    if not tokens:
        return None
    quoted = ['"' + t + '"' for t in tokens]
    return (" OR " if mode == "or" else " ").join(quoted)
