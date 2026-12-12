"""Manifest delle guide e download dei PDF dal Doc Center Nokia."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import httpx
import yaml

from .config import KbError


@dataclass(frozen=True)
class Guide:
    id: str
    title: str
    file: str


@dataclass(frozen=True)
class Manifest:
    release: str
    base_url: str
    guides: list[Guide]


@dataclass
class FetchReport:
    downloaded: list[str] = field(default_factory=list)
    present: list[str] = field(default_factory=list)
    missing: list[tuple[str, str]] = field(default_factory=list)


def load_manifest(path: Path) -> Manifest:
    path = Path(path)
    if not path.exists():
        raise KbError(f"Manifest non trovato: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    guides = [Guide(id=g["id"], title=g["title"], file=g["file"]) for g in data["guides"]]
    return Manifest(release=str(data["release"]), base_url=data["base_url"], guides=guides)


def fetch_guides(manifest: Manifest, dest: Path, client: httpx.Client | None = None) -> FetchReport:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    report = FetchReport()
    owns_client = client is None
    client = client or httpx.Client(timeout=120, follow_redirects=True)
    try:
        for guide in manifest.guides:
            target = dest / guide.file
            if target.exists():
                report.present.append(guide.id)
                continue
            try:
                resp = client.get(manifest.base_url + guide.file)
            except httpx.HTTPError as exc:
                report.missing.append((guide.id, f"error: {exc}"))
                continue
            if resp.status_code != 200:
                report.missing.append((guide.id, str(resp.status_code)))
                continue
            if not resp.content.startswith(b"%PDF"):
                report.missing.append((guide.id, "not-pdf"))
                continue
            part = target.with_suffix(target.suffix + ".part")
            part.write_bytes(resp.content)
            part.replace(target)
            report.downloaded.append(guide.id)
    finally:
        if owns_client:
            client.close()
    return report
