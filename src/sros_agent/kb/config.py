"""Percorsi e costanti per release della base di conoscenza."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

YANG_REPO = "https://github.com/nokia/7x50_YangModels"


class KbError(Exception):
    """Errore della base di conoscenza con un messaggio pensato per l'utente."""


@dataclass(frozen=True)
class ReleasePaths:
    release: str
    root: Path
    yang_dir: Path
    pdf_dir: Path
    sections_cache: Path
    manifest: Path
    eval_file: Path
    db_path: Path
    module_file: Path
    search_dirs: list[Path]


def release_paths(release: str, root: Path) -> ReleasePaths:
    root = Path(root)
    kb = root / "kb"
    yang_dir = kb / "sources" / "yang" / release
    return ReleasePaths(
        release=release,
        root=root,
        yang_dir=yang_dir,
        pdf_dir=kb / "sources" / "pdf" / release,
        sections_cache=kb / "sources" / "sections" / release,
        manifest=kb / "manifests" / f"{release}.yaml",
        eval_file=kb / "eval" / f"{release}.yaml",
        db_path=kb / f"sros-{release}.sqlite",
        module_file=yang_dir / "YANG" / "nokia-combined" / "nokia-conf.yang",
        search_dirs=[yang_dir / "YANG", yang_dir / "YANG" / "ietf"],
    )
