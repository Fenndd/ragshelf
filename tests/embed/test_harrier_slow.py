"""Local synthetic retrieval and real device-memory lifecycle acceptance check."""

import subprocess
import time

import numpy as np
import pytest

from ragshelf.config import apply_environment, load_settings
from ragshelf.embed import HarrierEmbedder
from ragshelf.chunking import Chunk
from ragshelf.index import BM25_TOKENIZER, IndexManifest, IndexStore


def memory_mib():
    output = subprocess.check_output([
        "nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits",
    ], text=True)
    return int(output.strip().splitlines()[0])


@pytest.mark.slow
def test_real_harrier_retrieval_and_unload(tmp_path):
    apply_environment(load_settings())
    baseline = memory_mib()
    embedder = HarrierEmbedder(batch_size=3)
    try:
        embedder.load()
        loaded = memory_mib()
        assert embedder.max_tokens >= 3532
        assert embedder.dtype == "torch.bfloat16"
        passages = [
            "Photosynthesis converts sunlight into chemical energy in plants. Chlorophyll absorbs light and plants release oxygen.",
            "The Roman Empire built roads and aqueducts throughout Europe. Its capital was Rome.",
            "Bread is baked from flour, water and yeast. Dough rises during fermentation before baking.",
        ]
        vectors = embedder.embed_passages(passages)
        queries = embedder.embed_queries([
            "How do plants convert sunlight into energy?",
            "Как растения превращают солнечный свет в энергию?",
        ])
        assert vectors.shape == (3, 1024)
        assert (np.argmax(queries @ vectors.T, axis=1) == [0, 0]).all()
        store = IndexStore(tmp_path, IndexManifest(
            embedder.model_id, embedder.revision, embedder.dimension,
            embedder.query_prompt, "synthetic", {}, "synthetic", "synthetic", BM25_TOKENIZER,
        ))
        chunks = [Chunk(f"fixture#{i}", "fixture", i, text, text, (), (1, 1),
                        ("paragraph",), 0, 0, False, 0, len(text))
                  for i, text in enumerate(passages)]
        store.upsert("fixture", chunks, embedder)
        for query in queries:
            assert store.dense_search(query, 1)[0]["id"] == "fixture#0"
        with pytest.raises(ValueError, match="model limit"):
            embedder.embed_passages(["plant " * (embedder.max_tokens + 1)])
    finally:
        embedder.unload()
    # Driver accounting may settle shortly after the final reference disappears.
    for _ in range(20):
        after = memory_mib()
        if abs(after - baseline) <= 100:
            break
        time.sleep(0.25)
    print(f"VRAM MiB before={baseline} loaded={loaded} after={after}; local model={embedder.path}")
    assert abs(after - baseline) <= 100
