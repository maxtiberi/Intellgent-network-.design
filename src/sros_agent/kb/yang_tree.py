"""Parsing del modulo YANG nokia-conf in nodi dell'albero MD-CLI."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from pyang import context, error, repository

from .config import KbError

DATA_NODES = {"container", "list", "leaf", "leaf-list"}
TRANSPARENT = {"choice", "case"}


@dataclass(frozen=True)
class YangNode:
    schema_path: str
    mdcli_path: str
    yang_path: str
    parent_schema_path: str
    name: str
    kind: str
    is_key: bool
    keys: tuple[str, ...]
    type_name: str | None
    base_type: str | None
    range: str | None
    enums: tuple[str, ...]
    pattern: str | None
    default: str | None
    mandatory: bool
    units: str | None
    description: str
    member_types: tuple[str, ...] = ()
    leafref_path: str | None = None


def _arg(stmt, keyword: str) -> str | None:
    sub = stmt.search_one(keyword)
    return sub.arg if sub is not None else None


def _type_chain(stmt) -> list:
    """Istruzioni `type` dalla più vicina al nodo fino al tipo built-in."""
    return _chain_from(stmt.search_one("type"))


def _chain_from(t) -> list:
    chain = []
    while t is not None:
        chain.append(t)
        typedef = getattr(t, "i_typedef", None)
        t = typedef.search_one("type") if typedef is not None else None
    return chain


def _typedef_attr(stmt, keyword: str) -> str | None:
    t = stmt.search_one("type")
    while t is not None:
        typedef = getattr(t, "i_typedef", None)
        if typedef is None:
            return None
        value = _arg(typedef, keyword)
        if value is not None:
            return value
        t = typedef.search_one("type")
    return None


def _union_members(union_type) -> tuple[list[str], list[str]]:
    """Membri di una union come 'base[:range]' ed enum di tutti i membri (anche annidati)."""
    members: list[str] = []
    enums: list[str] = []
    for member in union_type.search("type"):
        chain = _chain_from(member)
        base = chain[-1].arg
        if base == "union":
            sub_members, sub_enums = _union_members(chain[-1])
            members += sub_members
            enums += sub_enums
            continue
        rng = _first_in_chain(chain, "range") or _first_in_chain(chain, "length")
        members.append(f"{base}:{rng}" if rng else base)
        for t in chain:
            found = [e.arg for e in t.search("enum")]
            if found:
                enums += found
                break
    return members, enums


def _first_in_chain(chain: list, keyword: str) -> str | None:
    for t in chain:
        value = _arg(t, keyword)
        if value is not None:
            return value
    return None


def _make_node(stmt, module_name: str, names: list[str], mdcli: list[str], parent_keys: tuple[str, ...]) -> YangNode:
    kind = stmt.keyword
    if kind == "container" and stmt.search_one("presence") is not None:
        kind = "presence-container"
    keys = tuple(_arg(stmt, "key").split()) if stmt.keyword == "list" and _arg(stmt, "key") else ()
    type_name = base_type = rng = pattern = None
    enums: tuple[str, ...] = ()
    default = units = leafref_path = None
    members: tuple[str, ...] = ()
    if stmt.keyword in ("leaf", "leaf-list"):
        chain = _type_chain(stmt)
        if chain:
            type_name = chain[0].arg
            base_type = chain[-1].arg
            rng = _first_in_chain(chain, "range") or _first_in_chain(chain, "length")
            pattern = _first_in_chain(chain, "pattern")
            if base_type == "union":
                m, e = _union_members(chain[-1])
                members, enums = tuple(m), tuple(e)
            else:
                for t in chain:
                    found = [e.arg for e in t.search("enum")]
                    if found:
                        enums = tuple(found)
                        break
            if base_type == "leafref":
                leafref_path = _first_in_chain(chain, "path")
        default = _arg(stmt, "default") or _typedef_attr(stmt, "default")
        units = _arg(stmt, "units") or _typedef_attr(stmt, "units")
    return YangNode(
        schema_path=" ".join(names),
        mdcli_path=" ".join(mdcli),
        yang_path=f"/{module_name}:" + "/".join(names),
        parent_schema_path=" ".join(names[:-1]),
        name=stmt.arg,
        kind=kind,
        is_key=stmt.arg in parent_keys,
        keys=keys,
        type_name=type_name,
        base_type=base_type,
        range=rng,
        enums=enums,
        pattern=pattern,
        default=default,
        mandatory=_arg(stmt, "mandatory") == "true",
        units=units,
        description=" ".join((_arg(stmt, "description") or "").split()),
        member_types=members,
        leafref_path=leafref_path,
    )


def _walk(parent, module_name: str, names: list[str], mdcli: list[str], parent_keys: tuple[str, ...]) -> Iterator[YangNode]:
    for child in getattr(parent, "i_children", []):
        if child.keyword in TRANSPARENT:
            yield from _walk(child, module_name, names, mdcli, parent_keys)
            continue
        if child.keyword not in DATA_NODES:
            continue
        if names == ["configure"] and child.arg == "groups":
            continue  # copia speculare dell'intero albero
        child_names = names + [child.arg]
        child_mdcli = mdcli + [child.arg]
        node = _make_node(child, module_name, child_names, child_mdcli, parent_keys)
        yield node
        if node.keys:
            # MD-CLI: la prima chiave è posizionale, le successive si scrivono "<nome> <valore>"
            rendered = [f"<{node.keys[0]}>"]
            for k in node.keys[1:]:
                rendered += [k, f"<{k}>"]
            child_mdcli = child_mdcli + rendered
        yield from _walk(child, module_name, child_names, child_mdcli, node.keys)


def iter_nodes(module_file: Path, search_dirs: list[Path]) -> Iterator[YangNode]:
    module_file = Path(module_file)
    if not module_file.exists():
        raise KbError(f"Modulo YANG non trovato: {module_file}")
    repo = repository.FileRepository(":".join(str(d) for d in search_dirs), use_env=False)
    ctx = context.Context(repo)
    module = ctx.add_module(module_file.name, module_file.read_text(encoding="utf-8"))
    ctx.validate()
    errors = [e for e in ctx.errors if error.is_error(error.err_level(e[1]))]
    if module is None or errors:
        detail = "; ".join(f"{e[0]}: {e[1]}" for e in errors[:5])
        raise KbError(f"Errori di parsing YANG in {module_file.name}: {detail}")
    yield from _walk(module, module.arg, [], [], ())
