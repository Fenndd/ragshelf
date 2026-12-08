"""Reciprocal rank fusion; scores from separate retrievers are never added."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class FusedRank:
    chunk_id: str
    score: float
    dense_rank: int | None
    lexical_rank: int | None


def reciprocal_rank_fusion(dense: Sequence[str], lexical: Sequence[str], *, k: int = 60) -> list[FusedRank]:
    """Use one-based ranks, a zero contribution for absence, and ID order for ties.

    Duplicate IDs are rejected: a retriever must rank each chunk once.
    """
    if k <= 0:
        raise ValueError("RRF k must be positive")
    ranks = []
    for items in (dense, lexical):
        if len(set(items)) != len(items):
            raise ValueError("Duplicate chunk ID in rank list")
        ranks.append({item: rank for rank, item in enumerate(items, 1)})
    first, second = ranks
    result = [FusedRank(item, sum(1 / (k + source[item]) for source in ranks if item in source),
                        first.get(item), second.get(item)) for item in first.keys() | second.keys()]
    return sorted(result, key=lambda item: (-item.score, item.chunk_id))
