"""Estrazione di sezioni ripulite dai PDF delle guide SR OS."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf
import pymupdf4llm

BOILERPLATE = [
    re.compile(r"SPACER TEXT", re.I),
    re.compile(r"©\s*\d{4}\s*Nokia"),
    re.compile(r"Use subject to Terms available at", re.I),
    re.compile(r"3HE\s*\d{5}\s*\w+\s*TQZZA"),
]
_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\s+(.*)$")
_NORM_STRIP = re.compile(r"[#*_`]")


@dataclass(frozen=True)
class Section:
    guide_id: str
    guide_title: str
    section_number: str | None
    title: str
    page_start: int
    page_end: int
    text: str


def _norm(line: str) -> str:
    return " ".join(_NORM_STRIP.sub(" ", line).split()).lower()


def clean_page_texts(pages: list[str]) -> list[str]:
    split = [p.splitlines() for p in pages]
    frequent: set[str] = set()
    if len(pages) >= 3:
        counts = Counter(line.strip() for lines in split for line in set(lines) if line.strip())
        frequent = {line for line, c in counts.items() if c >= 0.6 * len(pages)}
    cleaned = []
    for lines in split:
        kept = [
            line
            for line in lines
            if not any(rx.search(line) for rx in BOILERPLATE) and line.strip() not in frequent
        ]
        cleaned.append("\n".join(kept).strip())
    return cleaned


def _split_title(raw: str) -> tuple[str | None, str]:
    m = _NUMBERED.match(raw.strip())
    return (m.group(1), m.group(2).strip()) if m else (None, raw.strip())


def extract_sections(pdf: Path, guide_id: str, guide_title: str) -> list[Section]:
    with pymupdf.open(str(pdf)) as doc:
        chunks = pymupdf4llm.to_markdown(doc, page_chunks=True, show_progress=False)
        toc = [e for e in doc.get_toc() if e[2] >= 1]
    pages = clean_page_texts([c["text"] for c in chunks])

    if not toc:
        return [
            Section(guide_id, guide_title, None, f"Page {i + 1}", i + 1, i + 1, text)
            for i, text in enumerate(pages)
            if text
        ]

    # documento come sequenza di (pagina 1-based, riga)
    lines: list[tuple[int, str]] = [(i + 1, ln) for i, text in enumerate(pages) for ln in text.splitlines()]
    first_line_of_page: dict[int, int] = {}
    for idx, (page, _) in enumerate(lines):
        first_line_of_page.setdefault(page, idx)

    starts: list[int] = []
    prev = 0
    for _, raw, page in toc:
        number, title = _split_title(raw)
        wanted = {_norm(raw), _norm(title)}
        start = None
        for idx in range(max(prev, first_line_of_page.get(page, len(lines))), len(lines)):
            if lines[idx][0] != page:
                break
            if _norm(lines[idx][1]) in wanted:
                start = idx
                break
        if start is None:
            start = max(prev, first_line_of_page.get(page, prev))
        starts.append(start)
        prev = start

    sections = []
    for i, (_, raw, page) in enumerate(toc):
        start = starts[i]
        end = starts[i + 1] if i + 1 < len(starts) else len(lines)
        body = lines[start:end]
        number, title = _split_title(raw)
        text = "\n".join(ln for _, ln in body).strip()
        page_end = body[-1][0] if body else page
        sections.append(Section(guide_id, guide_title, number, title, page, page_end, text))
    return sections
