"""Content-free chunk measurements for CLI inspection."""

from collections.abc import Sequence
from math import ceil
from statistics import median
from .core import CHUNKER_VERSION, Chunk


def format_chunk_stats(chunks: Sequence[Chunk]) -> str:
    sizes = sorted(c.token_count for c in chunks)
    embedded = [c.embedded_token_count for c in chunks]
    def percentile(ratio):
        return sizes[max(0, ceil(len(sizes) * ratio) - 1)] if sizes else 0
    return (
        f"Chunks: {len(chunks)} (chunker {CHUNKER_VERSION})\n"
        f"Text tokens: min={min(sizes, default=0)} median={median(sizes) if sizes else 0:g} "
        f"p90={percentile(.90)} p95={percentile(.95)} max={max(sizes, default=0)}\n"
        f"Embedded tokens: max={max(embedded, default=0)}\n"
        f"Oversized structural chunks: {sum(c.oversized for c in chunks)}"
    )
