"""Download sparse dei modelli YANG Nokia SR OS per una release."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import YANG_REPO, KbError, ReleasePaths

SPARSE_PATTERNS = ["YANG/*.yang", "YANG/ietf/", "YANG/nokia-combined/nokia-conf.yang"]


def _git(args: list[str], cwd: Path | None = None) -> None:
    proc = subprocess.run(
        ["git", "-c", "gc.auto=0", *args], cwd=cwd, capture_output=True, text=True
    )
    if proc.returncode != 0:
        raise KbError(f"git {' '.join(args[:2])} non riuscito: {proc.stderr.strip()[-500:]}")


def fetch_yang(paths: ReleasePaths) -> Path:
    """Scarica (se manca) il tag sros_<release> e restituisce il percorso di nokia-conf.yang."""
    if paths.module_file.exists():
        return paths.module_file
    if paths.yang_dir.exists():
        raise KbError(
            f"{paths.yang_dir} esiste ma non contiene nokia-conf.yang: rimuovi la cartella e riprova."
        )
    paths.yang_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".yang-{paths.release}-", dir=paths.yang_dir.parent))
    try:
        _git(["clone", "--depth", "1", "--branch", f"sros_{paths.release}", "--filter=blob:none",
              "--no-checkout", YANG_REPO, str(tmp / "repo")])
        repo = tmp / "repo"
        _git(["sparse-checkout", "set", "--no-cone", *SPARSE_PATTERNS], cwd=repo)
        _git(["checkout", "-q"], cwd=repo)
        repo.rename(paths.yang_dir)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not paths.module_file.exists():
        raise KbError(f"Il tag sros_{paths.release} non contiene YANG/nokia-combined/nokia-conf.yang")
    return paths.module_file
