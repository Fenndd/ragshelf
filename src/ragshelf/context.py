"""Pure context assembly; the caller supplies the generation route's tokenizer.

Budget policy: deduplicate chunk IDs (first hit wins), merge adjacent document
ordinals, then retain a complete-passage prefix in document/position order.
Stop before the first passage that exceeds the budget; never cut a passage or
skip ahead to fill space. This deterministic implementation choice avoids
claiming a truncated chunk as complete citation evidence. It does not optimize
relevance under the budget. T017 owns route-specific counting and the remaining
prompt/model context window, including instructions and the answer allowance.
"""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
import json
from typing import TYPE_CHECKING, Protocol

from ragshelf.config import ContextConfig

if TYPE_CHECKING:
    from ragshelf.retrieve.hybrid import SearchHit


class TokenCounter(Protocol):
    """Count serialized context with the intended generation tokenizer."""

    def count(self, text: str) -> int: ...


@dataclass(frozen=True)
class SourceChunk:
    """Original chunk identity and location, including every merged member."""

    id: str
    doc_id: str
    ordinal: int
    page_span: tuple[int, int]
    start: int
    end: int
    heading_path: tuple[str, ...]


@dataclass(frozen=True)
class ContextSource:
    label: str
    doc_id: str
    title: str | None
    authors: tuple[str, ...]
    year: int | None
    page_span: tuple[int, int]
    chunks: tuple[SourceChunk, ...]
    text: str


@dataclass(frozen=True)
class AssembledContext:
    text: str
    sources: tuple[ContextSource, ...]
    token_count: int
    omitted_chunk_ids: tuple[str, ...]

    @property
    def label_to_chunks(self) -> dict[str, tuple[SourceChunk, ...]]:
        """Fresh mapping; mutating it cannot invalidate the context's sources."""
        return {source.label: source.chunks for source in self.sources}


def _serialize(sources: Iterable[ContextSource]) -> str:
    blocks = []
    for source in sources:
        payload = asdict(source)
        del payload['label']
        # All externally derived fields live in JSON, including source IDs and
        # metadata. Escaping angle brackets and ampersands prevents literal XML
        # boundary injection or entity re-interpretation. JSON also escapes
        # newlines and quotes, so forged labels cannot become structural lines.
        encoded = json.dumps(payload, ensure_ascii=True, separators=(',', ':'))
        encoded = encoded.replace('&', r'\u0026').replace('<', r'\u003c').replace('>', r'\u003e')
        blocks.append(f'<untrusted_source label="{source.label}">\n{encoded}\n</untrusted_source>')
    return '\n\n'.join(blocks)


def _merge_text(previous: dict, following: dict, text: str) -> str:
    overlap = following['overlap_chars']
    # Never infer overlap from coincidental repeated text. Remove only the
    # chunker's exact recorded prefix when offsets and bytes both corroborate it.
    if (0 < overlap <= len(following['text'])
            and overlap <= len(previous['text'])
            and following['start'] + overlap == previous['end']
            and previous['text'].endswith(following['text'][:overlap])):
        return text + following['text'][overlap:]
    if following['start'] == previous['end']:
        return text + following['text']
    return text + '\n\n' + following['text']


def assemble_context(hits: Iterable['SearchHit'], config: ContextConfig,
                     counter: TokenCounter) -> AssembledContext:
    """Assemble committed SearchHit chunk rows without I/O or model loading.

    The full escaped context (metadata, labels, delimiters and inter-source
    separators) is recounted for each addition, avoiding additive-token-count
    assumptions. Empty input or an over-budget first passage yields empty text.
    Delimiters mark data; they are not a guarantee of model injection resistance.
    """
    unique = {}
    for hit in hits:
        row = hit.chunk
        unique.setdefault(row['id'], row)
    rows = sorted(unique.values(), key=lambda row: (row['doc_id'], row['ordinal'], row['start'], row['id']))
    groups: list[list[dict]] = []
    for row in rows:
        if (groups and groups[-1][-1]['doc_id'] == row['doc_id']
                and groups[-1][-1]['ordinal'] + 1 == row['ordinal']):
            groups[-1].append(row)
        else:
            groups.append([row])

    sources: list[ContextSource] = []
    serialized = ''
    total = counter.count(serialized)
    if total < 0 or total > config.max_tokens:
        raise ValueError('Token counter cannot represent empty context within budget')
    for group in groups:
        first = group[0]
        body = first['text']
        for previous, following in zip(group, group[1:]):
            body = _merge_text(previous, following, body)
        chunks = tuple(SourceChunk(row['id'], row['doc_id'], row['ordinal'],
                                   tuple(row['page_span']), row['start'], row['end'],
                                   tuple(row['heading_path'])) for row in group)
        source = ContextSource(f'[S{len(sources) + 1}]', first['doc_id'], first.get('title'),
                               tuple(first.get('authors') or ()), first.get('year'),
                               (min(c.page_span[0] for c in chunks), max(c.page_span[1] for c in chunks)),
                               chunks, body)
        candidate = _serialize([*sources, source])
        count = counter.count(candidate)
        if count < 0:
            raise ValueError('Token counter returned a negative count')
        if count > config.max_tokens:
            break
        sources.append(source)
        serialized, total = candidate, count
    retained = {chunk.id for source in sources for chunk in source.chunks}
    return AssembledContext(serialized, tuple(sources), total,
                            tuple(row['id'] for row in rows if row['id'] not in retained))
