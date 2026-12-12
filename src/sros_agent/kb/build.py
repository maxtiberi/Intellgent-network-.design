"""Costruzione della base di conoscenza e CLI `sros-kb`."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .chunking import chunk_sections
from .config import KbError, ReleasePaths, release_paths
from .db import create_schema, insert_yang_nodes, open_db, set_meta
from .doc_fetch import fetch_guides, load_manifest
from .docs import insert_chunks
from .embed import Embedder, EmbedderUnavailable, OllamaEmbedder
from .pdf_extract import Section, extract_sections
from .yang_fetch import fetch_yang
from .yang_tree import iter_nodes

DEFAULT_RELEASE = "25.10.r1"


@dataclass
class BuildReport:
    release: str
    yang_nodes: int = 0
    guides_indexed: list[str] = field(default_factory=list)
    guides_missing: list[str] = field(default_factory=list)
    guides_failed: list[tuple[str, str]] = field(default_factory=list)
    chunks: int = 0
    seconds: float = 0.0


def _sections(paths: ReleasePaths, pdf: Path, guide_id: str, title: str) -> list[Section]:
    cache = paths.sections_cache / f"{guide_id}.json"
    if cache.exists() and cache.stat().st_mtime >= pdf.stat().st_mtime:
        return [Section(**d) for d in json.loads(cache.read_text(encoding="utf-8"))]
    sections = extract_sections(pdf, guide_id, title)
    paths.sections_cache.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps([asdict(s) for s in sections]), encoding="utf-8")
    return sections


def _guides_to_index(paths: ReleasePaths) -> tuple[list[tuple[str, str, Path]], list[str]]:
    manifest = load_manifest(paths.manifest) if paths.manifest.exists() else None
    by_file = {g.file: g for g in manifest.guides} if manifest else {}
    pdfs = sorted(paths.pdf_dir.glob("*.pdf")) if paths.pdf_dir.exists() else []
    found = []
    for pdf in pdfs:
        g = by_file.get(pdf.name)
        found.append((g.id, g.title, pdf) if g else (pdf.stem.lower(), pdf.stem, pdf))
    present = {p.name for p in pdfs}
    missing = [g.id for g in manifest.guides if g.file not in present] if manifest else []
    return found, missing


def build_kb(release: str, root: Path, embedder: Embedder | None, skip_docs: bool = False) -> BuildReport:
    started = time.monotonic()
    paths = release_paths(release, root)
    report = BuildReport(release=release)
    if not skip_docs:
        if embedder is None:
            raise KbError("Serve un embedder per indicizzare i documenti (oppure usa --skip-docs).")
        embedder.check()
    module = fetch_yang(paths)

    paths.db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = paths.db_path.with_suffix(".sqlite.tmp")
    tmp.unlink(missing_ok=True)
    try:
        conn = open_db(tmp)
        create_schema(conn, embed_dim=embedder.dim if embedder else 768)
        set_meta(
            conn,
            release=release,
            built_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            embed_model=embedder.model if (embedder and not skip_docs) else "none",
            embed_dim=str(embedder.dim if embedder else 768),
        )
        report.yang_nodes = insert_yang_nodes(conn, iter_nodes(module, paths.search_dirs))
        if not skip_docs:
            guides, report.guides_missing = _guides_to_index(paths)
            for n, (guide_id, title, pdf) in enumerate(guides, start=1):
                t0 = time.monotonic()
                _log(f"[{n}/{len(guides)}] {guide_id}: estrazione e indicizzazione…")
                try:
                    chunks = chunk_sections(_sections(paths, pdf, guide_id, title))
                    added = insert_chunks(conn, chunks, embedder)  # tutto o niente per guida
                except EmbedderUnavailable:
                    raise  # Ollama giù: inutile proseguire, la KB precedente resta intatta
                except Exception as exc:  # una guida difettosa non deve buttare via le altre
                    report.guides_failed.append((guide_id, f"{type(exc).__name__}: {exc}"))
                    _log(f"[{n}/{len(guides)}] {guide_id}: ERRORE {type(exc).__name__}: {exc}")
                    continue
                report.chunks += added
                report.guides_indexed.append(guide_id)
                _log(f"[{n}/{len(guides)}] {guide_id}: {added} chunk in {time.monotonic() - t0:.0f}s")
        conn.close()
        os.replace(tmp, paths.db_path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    report.seconds = round(time.monotonic() - started, 1)
    return report


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _print_build(rep: BuildReport) -> None:
    print(f"Release {rep.release}: {rep.yang_nodes} nodi YANG, {rep.chunks} chunk, {rep.seconds}s")
    print(f"  guide indicizzate ({len(rep.guides_indexed)}): {', '.join(rep.guides_indexed) or '-'}")
    if rep.guides_missing:
        print(f"  guide mancanti ({len(rep.guides_missing)}): {', '.join(rep.guides_missing)}")
    for gid, why in rep.guides_failed:
        print(f"  guida NON indicizzata {gid}: {why}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sros-kb", description="Base di conoscenza SR OS")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("fetch-docs", "build"):
        p = sub.add_parser(name)
        p.add_argument("--release", default=DEFAULT_RELEASE)
        p.add_argument("--root", type=Path, default=Path.cwd())
        if name == "build":
            p.add_argument("--skip-docs", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "fetch-docs":
            paths = release_paths(args.release, args.root)
            rep = fetch_guides(load_manifest(paths.manifest), paths.pdf_dir)
            print(f"scaricate: {', '.join(rep.downloaded) or '-'}")
            print(f"già presenti: {', '.join(rep.present) or '-'}")
            for gid, why in rep.missing:
                print(f"MANCANTE {gid}: {why}")
        elif args.cmd == "build":
            embedder = None if args.skip_docs else OllamaEmbedder(os.environ.get("OLLAMA_URL", "http://localhost:11434"))
            rep = build_kb(args.release, args.root, embedder, skip_docs=args.skip_docs)
            _print_build(rep)
            if rep.guides_failed:
                return 2
    except KbError as exc:
        print(f"Errore: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
