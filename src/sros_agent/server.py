"""Server MCP `sros-agent`: consultazione della base di conoscenza SR OS."""

from __future__ import annotations

import os
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from mcp.server import MCPServer

from .kb.commands import list_children as _list_children
from .kb.commands import lookup_command as _lookup_command
from .kb.commands import resolve_path
from .kb.config import KbError
from .kb.db import get_meta, open_db
from .kb.docs import get_section as _get_section
from .kb.docs import search_docs as _search_docs
from .kb.embed import Embedder, OllamaEmbedder

DEFAULT_DB = "kb/sros-25.10.r1.sqlite"


def _node_dict(node) -> dict:
    d = asdict(node)
    d["keys"] = list(node.keys)
    d["enums"] = list(node.enums)
    return d


def create_server(db_path: Path, embedder: Embedder | None) -> MCPServer:
    db_path = Path(db_path)
    if not db_path.exists():
        raise KbError(f"KB non trovata: {db_path} — esegui `make kb`")
    with closing(open_db(db_path)) as conn:
        release = get_meta(conn).get("release", "?")
    label = f"Nokia SR OS {release.upper()}"

    def conn():
        return closing(open_db(db_path))

    server = MCPServer(
        "sros-agent",
        instructions=(
            f"Base di conoscenza locale {label}: albero dei comandi MD-CLI (dai modelli YANG nokia-conf) "
            "e guide di prodotto. Usa lookup_command/list_children per la sintassi esatta e search_docs/"
            "get_section per motivare le scelte di design."
        ),
    )

    @server.tool(description=f"Release, data di build e contenuti della base di conoscenza ({label}).")
    def kb_info() -> dict:
        with conn() as c:
            meta = get_meta(c)
            return {
                "release": meta.get("release"),
                "built_at": meta.get("built_at"),
                "embed_model": meta.get("embed_model"),
                "yang_nodes": c.execute("SELECT count(*) FROM yang_nodes").fetchone()[0],
                "doc_chunks": c.execute("SELECT count(*) FROM doc_chunks").fetchone()[0],
                "guides": [r[0] for r in c.execute("SELECT DISTINCT guide_id FROM doc_chunks ORDER BY guide_id")],
            }

    @server.tool(
        description=(
            f"Ricerca nelle guide di prodotto {label} (parole chiave + significato). "
            "Restituisce estratti con guida, sezione e pagina; filtra con guide=<guide_id>."
        )
    )
    def search_docs(query: str, guide: str | None = None, k: int = 8) -> dict:
        with conn() as c:
            return {"results": [asdict(h) for h in _search_docs(c, embedder, query, guide=guide, k=k)]}

    @server.tool(description=f"Testo completo di un chunk di documentazione {label} dato il suo chunk_id.")
    def get_section(chunk_id: str) -> dict:
        with conn() as c:
            return _get_section(c, chunk_id) or {"error": "not found"}

    @server.tool(
        description=(
            f"Cerca comandi MD-CLI {label}: per parole chiave (es. 'ti-lfa labels') oppure per percorso "
            "full-context (es. 'configure router \"Base\" isis 0 loopfree-alternate'), che restituisce il nodo "
            "e i suoi figli; se il percorso non esiste, 'bad_token' indica la prima parola sbagliata e i "
            "risultati vengono dalla ricerca per parole chiave. Ogni risultato ha tipo, valori ammessi "
            "(enums, member_types per le union), default e descrizione."
        )
    )
    def lookup_command(query: str, k: int = 20) -> dict:
        with conn() as c:
            out: dict = {"results": [_node_dict(n) for n in _lookup_command(c, query, k=k)]}
            if query.strip().startswith(("configure", "/configure")):
                res = resolve_path(c, query)
                out["resolved"], out["bad_token"] = res.schema_path, res.bad_token
            return out

    @server.tool(
        description=(
            f"Figli di un contesto MD-CLI {label}. Accetta sintassi full-context; 'bad_token' indica "
            "la prima parola che non esiste nell'albero."
        )
    )
    def list_children(path: str) -> dict:
        with conn() as c:
            res = resolve_path(c, path)
            children = _list_children(c, path)
            return {"resolved": res.schema_path, "bad_token": res.bad_token,
                    "children": [_node_dict(n) for n in children]}

    return server


def main() -> None:
    db = Path(os.environ.get("SROS_KB_DB", DEFAULT_DB))
    embedder = OllamaEmbedder(os.environ.get("OLLAMA_URL", "http://localhost:11434"))
    create_server(db, embedder).run("stdio")


if __name__ == "__main__":
    main()
