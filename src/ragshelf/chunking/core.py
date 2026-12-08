"""Lossless recursive splitting of normalized, ordered document blocks."""

import hashlib
import json
import re
from dataclasses import dataclass

from ragshelf.config import ChunkingConfig
from ragshelf.documents import Document
from .tokenizer import TokenCounter

CHUNKER_VERSION = "1"
_WHOLE = frozenset({"table", "equation", "code", "caption"})
_OVERSIZE = frozenset({"table", "equation", "code"})


class ChunkingError(ValueError):
    """Input cannot meet the chunk contract; messages never contain source text."""


@dataclass(frozen=True, slots=True)
class Chunk:
    id: str
    doc_id: str
    ordinal: int
    text: str
    embedded_text: str
    heading_path: tuple[str, ...]
    page_span: tuple[int, int]
    block_types: tuple[str, ...]
    token_count: int
    embedded_token_count: int
    oversized: bool
    start: int
    end: int
    overlap_chars: int = 0
    section_key: str = ""
    local_ordinal: int = 0


@dataclass(frozen=True)
class _Span:
    start: int
    end: int
    kind: str
    page: int


@dataclass
class _Section:
    start: int
    end: int
    path: tuple[str, ...]
    keys: tuple[str, ...]


def document_body(document: Document) -> str:
    """Canonical body serialization used for coverage and chunk offsets."""
    return "\n\n".join(block.text for block in document.blocks)


def _layout(document: Document):
    body = document_body(document)
    spans = []
    sections = []
    headings: list[tuple[int, str, int]] = []
    occurrences = {}
    title = document.metadata.title
    offset = 0
    for index, block in enumerate(document.blocks):
        # Separators belong to the following block, ensuring exact coverage even
        # when a section boundary coincides with a chunk boundary.
        start = offset
        if index:
            offset += 2
        if block.type == "heading":
            headings = [entry for entry in headings if entry[0] < block.level]
            sibling = (tuple(headings), block.level, block.text)
            occurrence = occurrences.get(sibling, 0)
            occurrences[sibling] = occurrence + 1
            headings.append((block.level, block.text, occurrence))
            key = "s-" + hashlib.sha256(json.dumps(headings, ensure_ascii=False,
                separators=(",", ":")).encode("utf-8")).hexdigest()[:16]
            path = tuple(text for _, text, _ in headings)
            if title and (not path or path[0] != title):
                path = (title,) + path
            if sections:
                sections[-1].end = start
            sections.append(_Section(start, 0, path, (key,)))
        elif not sections:
            sections.append(_Section(start, 0, (title,) if title else (), ("preamble",)))
        offset += len(block.text)
        spans.append(_Span(start, offset, block.type, block.page))
    if sections:
        sections[-1].end = len(body)
    return body, spans, sections


def _split(text: str, start: int, end: int, counter: TokenCounter, limit: int, depth=0):
    """Prefer paragraph then sentence boundaries; finally split exact characters.

    No token decode round-trip: byte-level token pieces can split Unicode, and
    decoding slices can corrupt text. Every returned interval is a source slice.
    """
    if start == end:
        return []
    if counter.count(text[start:end]) <= limit:
        return [(start, end)]
    patterns = (r"\n\s*\n", r"(?<=[.!?。！？])\s+")
    if depth < len(patterns):
        cuts = [start] + [start + m.end() for m in re.finditer(patterns[depth], text[start:end])]
        if cuts[-1] != end:
            cuts.append(end)
        if len(cuts) > 2:
            result = []
            for a, b in zip(cuts, cuts[1:]):
                result.extend(_split(text, a, b, counter, limit, depth + 1))
            return result
        return _split(text, start, end, counter, limit, depth + 1)
    result = []
    while start < end:
        lo, hi = start + 1, end
        if counter.count(text[start:lo]) > limit:
            raise ChunkingError("A single Unicode character exceeds max_tokens")
        # The final candidate is always checked; token counts need not be
        # perfectly monotonic for this conservative boundary search to be safe.
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if counter.count(text[start:mid]) <= limit:
                lo = mid
            else:
                hi = mid - 1
        result.append((start, lo))
        start = lo
    return result


def chunk_document(document: Document, config: ChunkingConfig, counter: TokenCounter) -> tuple[Chunk, ...]:
    """Split the body in reading order; references are never considered.

    Small adjacent sections merge before splitting the resulting group.
    The first section's path labels that merged chunk. Structural blocks remain
    whole; oversized table/equation/code chunks are emitted alone and flagged.
    An oversized caption is an explicit error: the ADR keeps captions whole but
    T007 does not permit them to exceed the maximum.
    """
    body, spans, sections = _layout(document)
    if not body:
        return ()
    merged: list[_Section] = []
    for section in sections:
        if merged and (counter.count(body[merged[-1].start:merged[-1].end]) < config.min_section_tokens
                       or counter.count(body[section.start:section.end]) < config.min_section_tokens):
            prev = merged[-1]
            prev.end = section.end
            prev.keys += section.keys
            continue
        merged.append(section)

    ranges = []
    for section in merged:
        section_key = section.keys[0] if len(section.keys) == 1 else "g-" + hashlib.sha256(
            json.dumps(section.keys, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]
        units = []
        for span in spans:
            if span.start < section.start or span.end > section.end:
                continue
            size = counter.count(body[span.start:span.end])
            if span.kind in _WHOLE:
                if size > config.max_tokens and span.kind not in _OVERSIZE:
                    raise ChunkingError("An indivisible caption exceeds max_tokens")
                units.append((span.start, span.end, size > config.max_tokens))
            else:
                # Headings may be unusually long too; coverage takes priority
                # over treating a heading as an indivisible content block.
                units.extend((a, b, False) for a, b in _split(
                    body, span.start, span.end, counter, config.max_tokens))
        current_start = current_end = None
        previous = None
        overlap = 0

        def emit():
            nonlocal current_start, current_end, previous, overlap
            if current_start is not None:
                ranges.append((current_start, current_end, section.path, overlap, section_key))
                previous = (current_start, current_end)
                current_start = current_end = None
                overlap = 0

        for a, b, oversized in units:
            if oversized:
                emit()
                ranges.append((a, b, section.path, 0, section_key))
                previous = None  # never duplicate parts of an atomic block
                continue
            if current_start is not None and counter.count(body[current_start:b]) > config.target_tokens:
                emit()
            if current_start is None:
                current_start = a
                if previous and config.overlap_ratio:
                    # Overlap only complete previous units: atomic blocks can
                    # never be duplicated partially, and coverage stays exact.
                    budget = int(config.target_tokens * config.overlap_ratio)
                    for x, y, large in units:
                        if x < previous[0] or y > a or large:
                            continue
                        if (counter.count(body[x:a]) <= budget
                                and counter.count(body[x:b]) <= config.max_tokens):
                            current_start = x
                            overlap = a - x
                            break
            current_end = b
        emit()

    chunks = []
    local_ordinals = {}
    for ordinal, (start, end, path, overlap, section_key) in enumerate(ranges):
        local_ordinal = local_ordinals.get(section_key, 0)
        local_ordinals[section_key] = local_ordinal + 1
        text = body[start:end]
        touched = [s for s in spans if s.start < end and s.end > start]
        types = tuple(dict.fromkeys(s.kind for s in touched))
        size = counter.count(text)
        embedded = " > ".join(path) + "\n\n" + text if path else text
        chunks.append(Chunk(
            id=f"{document.doc_id}#{section_key}:{local_ordinal}-{hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]}",
            doc_id=document.doc_id, ordinal=ordinal, text=text, embedded_text=embedded,
            heading_path=path, page_span=(min(s.page for s in touched), max(s.page for s in touched)),
            block_types=types, token_count=size, embedded_token_count=counter.count(embedded),
            oversized=size > config.max_tokens, start=start, end=end, overlap_chars=overlap,
            section_key=section_key, local_ordinal=local_ordinal,
        ))
    return tuple(chunks)
