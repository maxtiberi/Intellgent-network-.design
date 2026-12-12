"""Suddivisione delle sezioni in chunk di dimensione controllata."""

from __future__ import annotations

from dataclasses import dataclass

from .pdf_extract import Section


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    guide_id: str
    guide_title: str
    section_number: str | None
    title: str
    page_start: int
    page_end: int
    text: str


def _windows(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    out = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            cut = max(text.rfind(" ", start, end), text.rfind("\n", start, end))
            if cut > start + max_chars // 2:
                end = cut
        out.append(text[start:end])
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return out


OVERLAP = 500


def chunk_sections(sections: list[Section], max_chars: int = 6000, overlap: int = OVERLAP) -> list[Chunk]:
    chunks = []
    used: dict[str, int] = {}
    for s in sections:
        anchor = s.section_number or f"p{s.page_start}"
        # segnalibri senza numero sulla stessa pagina (o numeri ripetuti): rendi l'ancora unica
        seen = used.get(anchor, 0)
        used[anchor] = seen + 1
        if seen:
            anchor = f"{anchor}-{seen + 1}"
        for i, piece in enumerate(_windows(s.text, max_chars, overlap)):
            chunks.append(
                Chunk(
                    chunk_id=f"{s.guide_id}:{anchor}:{i}",
                    guide_id=s.guide_id,
                    guide_title=s.guide_title,
                    section_number=s.section_number,
                    title=s.title,
                    page_start=s.page_start,
                    page_end=s.page_end,
                    text=piece,
                )
            )
    return chunks
