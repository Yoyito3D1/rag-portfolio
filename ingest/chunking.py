"""Split Markdown documents into chunks small enough to embed, big enough to mean something.

Strategy (deliberately simple, no libraries):
1. Split on Markdown headings, so a chunk never mixes two jobs or two projects.
2. If a section is still too long, pack whole paragraphs up to MAX_CHARS.
3. If a single paragraph is too long, fall back to packing sentences.
Each chunk remembers its heading path ("Experience > Acme"), which is also
embedded with the text: it gives short chunks the context they lack on their own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_CHARS = 700
MIN_CHARS = 200  # sibling sections shorter than this get merged

HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    heading: str
    text: str

    @property
    def text_for_embedding(self) -> str:
        return f"{self.heading}\n{self.text}" if self.heading else self.text


def split_sections(markdown: str) -> list[tuple[str, str]]:
    """Return (heading path, body) pairs. Text before the first heading gets an empty path."""
    sections: list[tuple[str, str]] = []
    path: list[str] = []
    body: list[str] = []

    def flush() -> None:
        text = "\n".join(body).strip()
        if text:
            sections.append((" > ".join(path), text))
        body.clear()

    for line in markdown.splitlines():
        match = HEADING.match(line)
        if match:
            flush()
            level = len(match.group(1))
            path[:] = path[: level - 1] + [match.group(2)]
        else:
            body.append(line)
    flush()
    return sections


def pack(pieces: list[str], max_chars: int, joiner: str) -> list[str]:
    """Greedily join pieces in order without exceeding max_chars (a lone oversized piece is kept whole)."""
    packed: list[str] = []
    current = ""
    for piece in pieces:
        candidate = f"{current}{joiner}{piece}" if current else piece
        if current and len(candidate) > max_chars:
            packed.append(current)
            current = piece
        else:
            current = candidate
    if current:
        packed.append(current)
    return packed


def split_long_text(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    pieces: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) <= max_chars:
            pieces.append(paragraph)
        else:
            pieces.extend(pack(SENTENCE_END.split(paragraph), max_chars, " "))
    return pack(pieces, max_chars, "\n\n")


def _parent(heading: str) -> str:
    return heading.rsplit(" > ", 1)[0] if " > " in heading else ""


def merge_small_sections(
    sections: list[tuple[str, str]], min_chars: int = MIN_CHARS, max_chars: int = MAX_CHARS
) -> list[tuple[str, str]]:
    """Join runs of tiny sibling sections ("Skills > Databases", "Skills > Security"...) into one chunk.

    A 60-character passage has too little meaning to be found reliably; grouped under their
    parent heading, small sections retrieve much better. Only consecutive siblings that are each
    shorter than min_chars are merged, and a merged chunk never grows past max_chars.
    """
    merged: list[tuple[str, str]] = []
    run: list[tuple[str, str]] = []

    def flush() -> None:
        if len(run) == 1:
            merged.append(run[0])
        elif run:
            text = "\n\n".join(f"{h.rsplit(' > ', 1)[-1]}: {body}" for h, body in run)
            merged.append((_parent(run[0][0]), text))
        run.clear()

    for heading, body in sections:
        small = len(body) < min_chars and _parent(heading) != ""
        if run and small and _parent(heading) == _parent(run[0][0]):
            candidate = sum(len(h) + len(b) + 4 for h, b in run) + len(heading) + len(body)
            if candidate <= max_chars:
                run.append((heading, body))
                continue
        flush()
        if small:
            run.append((heading, body))
        else:
            merged.append((heading, body))
    flush()
    return merged


def chunk_document(source: str, markdown: str, max_chars: int = MAX_CHARS) -> list[Chunk]:
    stem = re.sub(r"\.md$", "", source)
    chunks: list[Chunk] = []
    for heading, body in merge_small_sections(split_sections(markdown), max_chars=max_chars):
        for text in split_long_text(body, max_chars):
            chunks.append(Chunk(id=f"{stem}-{len(chunks) + 1}", source=source, heading=heading, text=text))
    return chunks
