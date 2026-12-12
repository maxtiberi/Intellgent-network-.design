"""Ricerca e navigazione dell'albero dei comandi MD-CLI."""

from __future__ import annotations

import shlex
import sqlite3
from dataclasses import dataclass

from .db import fts_query, row_to_node
from .yang_tree import YangNode

_SKIP_TOKENS = {"{", "}"}


@dataclass(frozen=True)
class Resolution:
    schema_path: str | None
    bad_token: str | None


def _node(conn: sqlite3.Connection, schema_path: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM yang_nodes WHERE schema_path = ?", (schema_path,)).fetchone()


def _tokens(text: str) -> list[str]:
    try:
        tokens = shlex.split(text)
    except ValueError:
        tokens = text.split()
    if tokens and tokens[0].startswith("/"):
        tokens[0] = tokens[0][1:]
    return [t for t in tokens if t and t not in _SKIP_TOKENS]


def resolve_mdcli(conn: sqlite3.Connection, text: str) -> Resolution:
    """Trova il nodo dello schema indicato da una riga MD-CLI full-context.

    Dopo una list salta tanti token quante sono le sue chiavi; arrivato a un
    leaf o leaf-list considera il resto come valori.
    """
    tokens = _tokens(text)
    current: str | None = None
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        candidate = tok if current is None else f"{current} {tok}"
        row = _node(conn, candidate)
        if row is None:
            return Resolution(current, tok)
        current = candidate
        i += 1
        if row["kind"] == "list":
            i += len(row_to_node(row).keys)
        elif row["kind"] in ("leaf", "leaf-list"):
            break
    return Resolution(current, None)


def resolve_path(conn: sqlite3.Connection, path: str) -> Resolution:
    """Accetta uno schema_path esatto ("configure router isis") o una riga MD-CLI full-context."""
    normalized = " ".join(_tokens(path))
    if _node(conn, normalized) is not None:
        return Resolution(normalized, None)
    return resolve_mdcli(conn, path)


def _schema_path_for(conn: sqlite3.Connection, path: str) -> str | None:
    return resolve_path(conn, path).schema_path


def list_children(conn: sqlite3.Connection, path: str) -> list[YangNode]:
    schema_path = _schema_path_for(conn, path)
    if schema_path is None:
        return []
    rows = conn.execute(
        "SELECT * FROM yang_nodes WHERE parent_schema_path = ? ORDER BY id", (schema_path,)
    ).fetchall()
    return [row_to_node(r) for r in rows]


def lookup_command(conn: sqlite3.Connection, query: str, k: int = 20) -> list[YangNode]:
    stripped = (query or "").strip()
    if stripped.startswith(("configure", "/configure")):
        schema_path = _schema_path_for(conn, stripped)
        if schema_path is None:
            return []
        node = row_to_node(_node(conn, schema_path))
        return ([node] + list_children(conn, schema_path))[:k]
    for mode in ("and", "or"):
        expr = fts_query(stripped, mode)
        if expr is None:
            return []
        rows = conn.execute(
            """SELECT n.* FROM yang_fts JOIN yang_nodes n ON n.id = yang_fts.rowid
               WHERE yang_fts MATCH ? ORDER BY bm25(yang_fts), length(n.schema_path) LIMIT ?""",
            (expr, k),
        ).fetchall()
        if rows:
            return [row_to_node(r) for r in rows]
    return []
