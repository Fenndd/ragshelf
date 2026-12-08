import pytest

from ragshelf.retrieve.fusion import reciprocal_rank_fusion


def test_known_rank_lists_and_missing_items():
    hits = reciprocal_rank_fusion(['a', 'b', 'c'], ['b', 'd', 'a'], k=60)
    assert [h.chunk_id for h in hits] == ['b', 'a', 'd', 'c']
    assert hits[0].score == pytest.approx(1/62 + 1/61)
    assert (hits[2].dense_rank, hits[2].lexical_rank) == (None, 2)
    assert (hits[3].dense_rank, hits[3].lexical_rank) == (3, None)


def test_symmetric_tie_is_resolved_by_id_and_k_changes_scores():
    hits = reciprocal_rank_fusion(['z', 'a'], ['a', 'z'], k=1)
    assert [h.chunk_id for h in hits] == ['a', 'z']
    assert hits[0].score == pytest.approx(1/2 + 1/3)
    assert reciprocal_rank_fusion([], []) == []
    assert reciprocal_rank_fusion(['a'], [])[0].score == pytest.approx(1/61)


@pytest.mark.parametrize('dense,lexical,k', [(['a','a'], [], 60), ([], ['a','a'], 60), ([], [], 0)])
def test_invalid_ranks_or_k(dense, lexical, k):
    with pytest.raises(ValueError):
        reciprocal_rank_fusion(dense, lexical, k=k)
