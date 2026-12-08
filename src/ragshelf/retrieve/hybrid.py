"""Translate, retrieve dense and lexical candidates, and fuse their ranks."""

from dataclasses import dataclass
from contextlib import nullcontext

from ragshelf.config import Settings, apply_environment
from ragshelf.embed import Embedder, HarrierEmbedder
from ragshelf.index import IndexStore
from ragshelf.llm.base import ChatClient
from ragshelf.retrieve.fusion import FusedRank, reciprocal_rank_fusion
from ragshelf.retrieve.translate import TranslatedQuery, translate_query
from ragshelf.retrieve.rerank import Qwen3Reranker, rerank
from ragshelf.models.llama_server import LocalServer, ModelLifecycle
from ragshelf.trace import SearchTrace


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
             settings: Settings, *, trace: SearchTrace | None = None) -> SearchResult:
    """Retrieve from an existing version without changing the current pointer.

    The caller owns the loaded embedder and its lifecycle. The complete candidate
    union is returned for the later reranking stage.
    """
    manifest = store.manifest
    if (embedder.model_id, embedder.revision, embedder.query_prompt, embedder.dimension) != (
        manifest.embedder_id, manifest.embedder_revision, manifest.query_prompt_name, manifest.dimension
    ):
        raise ValueError("Query embedder does not match the current index manifest")
    measure = trace.measure if trace is not None else lambda stage: nullcontext()
    with measure("snapshot"):
        snapshot = store.snapshot()
        rows = {row["id"]: row for row in snapshot.rows()}
    if not rows:
        return SearchResult(query, ())
    with measure("query_embedding"):
        vector = embedder.embed_queries([query.english])[0]
    config = settings.retrieval
    # Resolve equal scores among returned candidates by ID. Membership when a
    # score tie crosses a backend's top-k cutoff is defined by that backend.
    with measure("dense"):
        dense = sorted(snapshot.dense_search(vector, config.dense_top_k),
                       key=lambda row: (row["_distance"], row["id"]))
    if trace is not None:
        trace.record["candidates"]["dense"] = [
            {"chunk_id": row["id"], "rank": rank, "score": float(row["_distance"])}
            for rank, row in enumerate(dense, 1)]
    with measure("lexical"):
        lexical = sorted(snapshot.lexical_search(query.english, config.lexical_top_k),
                         key=lambda item: (-item[1], item[0]))
    if trace is not None:
        trace.record["candidates"]["lexical"] = [
            {"chunk_id": item[0], "rank": rank, "score": float(item[1])}
            for rank, item in enumerate(lexical, 1)]
    with measure("fusion"):
        fused = reciprocal_rank_fusion([row["id"] for row in dense],
                                      [item[0] for item in lexical], k=config.rrf_k)
    if trace is not None:
        trace.record["candidates"]["fusion"] = [
            {"chunk_id": item.chunk_id, "rank": rank, "score": item.score,
             "dense_rank": item.dense_rank, "lexical_rank": item.lexical_rank}
            for rank, item in enumerate(fused, 1)]
    # Vectors are an index detail, not part of a search result.
    return SearchResult(query, tuple(SearchHit({key: value for key, value in rows[item.chunk_id].items()
                                              if key != "vector"}, item) for item in fused))


def rerank_result(result: SearchResult, scorer, settings: Settings, *,
                  trace: SearchTrace | None = None) -> SearchResult:
    candidates = result.hits[:settings.retrieval.rerank_depth]
    with trace.measure("rerank") if trace is not None else nullcontext():
        ranked = rerank(result.query.english, [hit.chunk["embedded_text"] for hit in candidates],
                        scorer, top_n=max(1, len(candidates)))
    if trace is not None:
        trace.record["candidates"]["rerank"] = [
            {"chunk_id": candidates[item.index].ranks.chunk_id, "rank": rank,
             "score": item.score, "fused_rank": item.index + 1}
            for rank, item in enumerate(ranked, 1)]
    ranked = ranked[:settings.retrieval.context_top_n]
    return SearchResult(result.query, tuple(SearchHit(candidates[item.index].chunk,
                        candidates[item.index].ranks, item.score, item.index + 1) for item in ranked))


def search(query: str, settings: Settings, client: ChatClient | None = None, *,
           no_trace: bool = False) -> SearchResult:
    """Translate, fuse and rerank with explicitly owned sequential model stages.

    Built-in local clients participate in the owned GPU lifecycle. An injected
    protocol-only client without route metadata owns its transport/resources;
    its caller must coordinate any external GPU process before model loading.
    """
    from ragshelf.llm import create_chat_client

    with SearchTrace(query, settings, enabled=not no_trace) as trace:
        with trace.measure("index_open"):
            store = IndexStore.open_current(settings.paths.index)
        trace.record["index_id"] = store.index_id
        apply_environment(settings)
        lifecycle = ModelLifecycle()
        try:
            with trace.measure("translation"):
                if (getattr(client, 'route', None) if client is not None else settings.llm.route) == "local":
                    lifecycle.use(LocalServer(settings))
                translated = translate_query(query, client if client is not None else create_chat_client(settings))
            trace.record["query"].update(english=translated.english, language=translated.language,
                                         translated=translated.translated)
            with trace.measure("embedding_load"):
                embedder = HarrierEmbedder(settings.models.embedder_path,
                                          query_prompt=settings.models.embedder_query_prompt,
                                          model_id=settings.models.embedder_id)
                lifecycle.use(embedder)
            result = retrieve(translated, store, embedder, settings, trace=trace)
            with trace.measure("embedding_unload"):
                lifecycle.close()
            if not result.hits:
                return result
            with trace.measure("reranker_load"):
                scorer = lifecycle.use(Qwen3Reranker(settings.models.reranker_path))
            result = rerank_result(result, scorer, settings, trace=trace)
            trace.record["result_ids"] = [hit.ranks.chunk_id for hit in result.hits]
            return result
        finally:
            with trace.measure("cleanup"):
                lifecycle.close()
