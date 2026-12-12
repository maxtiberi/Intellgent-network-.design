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

    Dopo una list consuma le chiavi come in MD-CLI: la prima è posizionale (il
    nome della chiave è facoltativo), le successive si scrivono "<nome> <valore>"
    (un valore nudo è accettato come ripiego). Arrivato a un leaf o leaf-list
    considera il resto come valori.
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
            for key in row_to_node(row).keys:
                if i < len(tokens) and tokens[i] == key:
                    i += 1  # nome della chiave esplicito
                i += 1  # valore della chiave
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
        res = resolve_path(conn, stripped)
        if res.schema_path is not None and res.bad_token is None:
            node = row_to_node(_node(conn, res.schema_path))
            return ([node] + list_children(conn, res.schema_path))[:k]
        # percorso non valido: ripiega sulla ricerca per parole chiave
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
