"""Translate, retrieve dense and lexical candidates, and fuse their ranks."""

from dataclasses import dataclass

from ragshelf.config import Settings, apply_environment
from ragshelf.embed import Embedder, HarrierEmbedder
from ragshelf.index import IndexStore
from ragshelf.llm.base import ChatClient
from ragshelf.retrieve.fusion import FusedRank, reciprocal_rank_fusion
from ragshelf.retrieve.translate import TranslatedQuery, translate_query
from ragshelf.retrieve.rerank import Qwen3Reranker, rerank
from ragshelf.models.llama_server import LocalServer, ModelLifecycle


@dataclass(frozen=True)
class SearchHit:
    chunk: dict
    ranks: FusedRank
    reranker_score: float | None = None
    fused_rank: int | None = None


@dataclass(frozen=True)
class SearchResult:
    query: TranslatedQuery
    hits: tuple[SearchHit, ...]


def retrieve(query: TranslatedQuery, store: IndexStore, embedder: Embedder,
             settings: Settings) -> SearchResult:
    """Retrieve from an existing version without changing the current pointer.

    The caller owns the loaded embedder and its lifecycle. The complete candidate
    union is returned for the later reranking stage.
    """
    manifest = store.manifest
    if (embedder.model_id, embedder.revision, embedder.query_prompt, embedder.dimension) != (
        manifest.embedder_id, manifest.embedder_revision, manifest.query_prompt_name, manifest.dimension
    ):
        raise ValueError("Query embedder does not match the current index manifest")
    snapshot = store.snapshot()
    rows = {row["id"]: row for row in snapshot.rows()}
    if not rows:
        return SearchResult(query, ())
    vector = embedder.embed_queries([query.english])[0]
    config = settings.retrieval
    # Resolve equal scores among returned candidates by ID. Membership when a
    # score tie crosses a backend's top-k cutoff is defined by that backend.
    dense = sorted(snapshot.dense_search(vector, config.dense_top_k),
                   key=lambda row: (row["_distance"], row["id"]))
    lexical = sorted(snapshot.lexical_search(query.english, config.lexical_top_k),
                     key=lambda item: (-item[1], item[0]))
    fused = reciprocal_rank_fusion([row["id"] for row in dense],
                                  [item[0] for item in lexical], k=config.rrf_k)
    # Vectors are an index detail, not part of a search result.
    return SearchResult(query, tuple(SearchHit({key: value for key, value in rows[item.chunk_id].items()
                                              if key != "vector"}, item) for item in fused))


def rerank_result(result: SearchResult, scorer, settings: Settings) -> SearchResult:
    candidates = result.hits[:settings.retrieval.rerank_depth]
    ranked = rerank(result.query.english, [hit.chunk["embedded_text"] for hit in candidates],
                    scorer, top_n=settings.retrieval.context_top_n)
    return SearchResult(result.query, tuple(SearchHit(candidates[item.index].chunk,
                        candidates[item.index].ranks, item.score, item.index + 1) for item in ranked))


def search(query: str, settings: Settings, client: ChatClient | None = None) -> SearchResult:
    """Translate, fuse and rerank with explicitly owned sequential model stages.

    Built-in local clients participate in the owned GPU lifecycle. An injected
    protocol-only client without route metadata owns its transport/resources;
    its caller must coordinate any external GPU process before model loading.
    """
    from ragshelf.llm import create_chat_client

    store = IndexStore.open_current(settings.paths.index)
    apply_environment(settings)
    lifecycle = ModelLifecycle()
    try:
        if (getattr(client, 'route', None) if client is not None else settings.llm.route) == "local":
            lifecycle.use(LocalServer(settings))
        translated = translate_query(query, client if client is not None else create_chat_client(settings))
        embedder = HarrierEmbedder(settings.models.embedder_path,
                                  query_prompt=settings.models.embedder_query_prompt,
                                  model_id=settings.models.embedder_id)
        lifecycle.use(embedder)
        result = retrieve(translated, store, embedder, settings)
        lifecycle.close()
        if not result.hits:
            return result
        scorer = lifecycle.use(Qwen3Reranker(settings.models.reranker_path))
        return rerank_result(result, scorer, settings)
    finally:
        lifecycle.close()
