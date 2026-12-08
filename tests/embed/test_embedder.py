import numpy as np
import pytest

from fakes import FakeEmbedder
from ragshelf.embed import HarrierEmbedder, _HarrierModel
from ragshelf.models import claim, release


def test_explicit_lifecycle_and_ownership():
    embedder = HarrierEmbedder()
    with pytest.raises(RuntimeError, match="Load"):
        embedder.embed_passages(["synthetic"])
    first, second = object(), object()
    claim(first)
    try:
        with pytest.raises(RuntimeError, match="Unload"):
            claim(second)
    finally:
        release(first)
    claim(second)
    release(second)


def test_prompt_budget_batch_and_rejection():
    class Tokenizer:
        def encode(self, text, **kwargs):
            assert kwargs == {"add_special_tokens": True, "truncation": False}
            return list(range(len(text) + 2))
    class Model:
        prompts = {"web_search_query": "QUERY: "}
        tokenizer = Tokenizer()
        max_seq_length = 14
        def get_sentence_embedding_dimension(self):
            return 3
        def encode(self, texts, **kwargs):
            calls.append(kwargs)
            return np.ones((len(texts), 3))
    calls = []
    embedder = _HarrierModel(batch_size=2)
    embedder._model = Model()
    assert embedder.embed_passages(["twelve chars"]).shape == (1, 3)
    assert calls[-1]["prompt"] == ""
    assert calls[-1]["batch_size"] == 2
    embedder.embed_queries(["short"])
    assert calls[-1]["prompt_name"] == "web_search_query"
    with pytest.raises(ValueError, match="model limit"):
        embedder.embed_queries(["too long"])
    assert len(calls) == 2
    assert embedder.embed_passages([]).shape == (0, 3)


def test_fake_is_repeatable():
    fake = FakeEmbedder()
    assert np.array_equal(fake.embed_passages(["test"]), fake.embed_queries(["test"]))
    assert not np.array_equal(fake.embed_passages(["test"]), fake.embed_passages(["other"]))
