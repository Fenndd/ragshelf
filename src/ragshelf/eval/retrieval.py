"""Page-derived binary chunk retrieval evaluation, with no text in metric artifacts."""

from collections import defaultdict
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from ragshelf.config import apply_environment, config_hash
from ragshelf.eval.gold import LANGUAGES, load_gold

SEMANTICS = {
    "version": "page-derived-binary-chunks-v1",
    "relevance": "exact doc_id and inclusive 1-based page_span overlap with any labelled physical page",
    "denominator": "all relevant chunk IDs in the pinned index, including unretrieved chunks",
    "duplicates": "deduplicate chunk IDs preserving first occurrence before ranking",
    "unanswerable": "run all queries; exclude empty-ground-truth intents from relevance means; count separately",
    "unmapped_answerable": "fail before loading models",
    "aggregation": "macro mean over answerable intents within each language and stage",
    "mrr": "reciprocal rank of first relevant chunk over the complete stage ranking; zero if absent",
    "ndcg@10": "binary gain, discount 1/log2(rank+1), ideal min(10, number of relevant indexed chunks)",
    "limitations": "page overlap can label unrelated text relevant; chunker changes alter the relevance universe",
}
STAGES = {"dense": "dense", "bm25": "lexical", "fused": "fusion", "reranked": "rerank"}


def relevant_chunks(intent, rows: list[dict]) -> set[str]:
    """Gold physical page numbers and chunk spans are both 1-based."""
    pages = {item.doc_id: set(item.pages) for item in intent.evidence}
    return {row["id"] for row in rows if row["doc_id"] in pages
            and row["page_span"] is not None
            and any(row["page_span"][0] <= page <= row["page_span"][1]
                    for page in pages[row["doc_id"]])}


def metrics(ranking, relevant: set[str]) -> dict[str, float] | None:
    """Standard binary retrieval metrics; undefined with no relevant items."""
    if not relevant:
        return None
    ranking = list(dict.fromkeys(ranking))
    hits = [item in relevant for item in ranking]
    result = {f"recall@{k}": sum(hits[:k]) / len(relevant) for k in (5, 10, 50)}
    result["mrr"] = next((1 / rank for rank, hit in enumerate(hits, 1) if hit), 0.0)
    dcg = sum(1 / math.log2(rank + 1) for rank, hit in enumerate(hits[:10], 1) if hit)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(10, len(relevant)) + 1))
    result["ndcg@10"] = dcg / ideal
    return result


def aggregate(records: list[dict]) -> dict:
    groups = defaultdict(list)
    for record in records:
        if record["answerable"]:
            for stage, values in record["metrics"].items():
                groups[(record["language"], stage)].append(values)
    return {language: {stage: {"queries": len(groups[(language, stage)]),
                               **{metric: mean(item[metric] for item in groups[(language, stage)])
                                  for metric in ("recall@5", "recall@10", "recall@50", "mrr", "ndcg@10")}}
                       for stage in STAGES} for language in LANGUAGES}


def compare(report: dict, baseline: dict) -> dict:
    """Reject incompatible populations/definitions rather than silently compare."""
    for key in ("schema_version", "gold_sha256", "semantics", "counts"):
        if report[key] != baseline[key]:
            raise ValueError(f"Baseline has incompatible {key}")
    return {"baseline_configuration_hash": baseline["configuration_hash"],
            "baseline_index_id": baseline["index_id"],
            "delta": {language: {stage: {name: value - baseline["metrics"][language][stage][name]
                                         for name, value in values.items() if name != "queries"}
                                   for stage, values in stages.items()}
                      for language, stages in report["metrics"].items()}}


def save_report(report: dict, output: Path, baseline: Path | None = None) -> None:
    if baseline is not None:
        report["comparison"] = compare(report, json.loads(baseline.read_text(encoding="utf-8")))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


class _PinnedStore:
    """Reuse a read-only generation and metadata without reloading all rows per query."""
    def __init__(self, store):
        self.store = store.snapshot()
        self.manifest = self.store.manifest
        self.cached_rows = self.store.rows()

    def snapshot(self):
        return self

    def rows(self):
        return self.cached_rows

    def dense_search(self, vector, k):
        return self.store.dense_search(vector, k)

    def lexical_search(self, query, k):
        return self.store.lexical_search(query, k)


class _Vectors:
    """Feed batched real model vectors to the unchanged retrieval implementation."""
    def __init__(self, embedder, queries, vectors):
        self.model_id, self.revision = embedder.model_id, embedder.revision
        self.query_prompt, self.dimension = embedder.query_prompt, embedder.dimension
        self.vectors = dict(zip(queries, vectors))

    def embed_queries(self, queries):
        return [self.vectors[query] for query in queries]


def run_retrieval(settings, *, gold: Path | None = None, progress=None) -> dict:
    """Run actual pipeline stages with one owned model at a time.

    Translation, embedding and reranking loads are amortized over the gold set.
    Full stage rankings come from SearchTrace, before context_top_n truncation.
    The route must be explicitly local: this command cannot spend cloud funds.
    """
    from ragshelf.embed import HarrierEmbedder
    from ragshelf.index import IndexStore
    from ragshelf.llm import create_chat_client
    from ragshelf.models.llama_server import LocalServer, ModelLifecycle
    from ragshelf.retrieve.hybrid import retrieve, rerank_result
    from ragshelf.retrieve.rerank import Qwen3Reranker
    from ragshelf.retrieve.translate import translate_query
    from ragshelf.trace import SearchTrace

    if settings.llm.route != "local":
        raise ValueError("Retrieval evaluation requires the explicitly configured local route")
    gold = gold or settings.paths.eval / "gold.jsonl"
    intents = load_gold(gold, library=settings.paths.library, parse_cache=settings.paths.cache / "parse")
    gold_hash = hashlib.sha256(gold.read_bytes()).hexdigest()
    store = IndexStore.open_current(settings.paths.index)
    pinned = _PinnedStore(store)
    relevant = {intent.id: relevant_chunks(intent, pinned.rows()) for intent in intents}
    if any(intent.answerable and not relevant[intent.id] for intent in intents):
        raise ValueError("Answerable gold intent has no mapped relevant indexed chunks")
    apply_environment(settings)
    notify = progress or (lambda phase, completed, total: None)
    jobs = [(intent, language) for intent in intents for language in LANGUAGES]
    lifecycle = ModelLifecycle()
    records = []
    with ExitStack() as stack:
        traces = [stack.enter_context(SearchTrace(getattr(intent.queries, language), settings))
                  for intent, language in jobs]
        for trace in traces:
            trace.record["index_id"] = store.index_id
        try:
            lifecycle.use(LocalServer(settings))
            client = create_chat_client(settings)
            translated = []
            for index, ((intent, language), trace) in enumerate(zip(jobs, traces), 1):
                with trace.measure("translation"):
                    query = translate_query(getattr(intent.queries, language), client)
                translated.append(query)
                trace.record["query"].update(english=query.english, language=query.language,
                                              translated=query.translated)
                notify("translation", index, len(jobs))
            lifecycle.close()
            embedder = lifecycle.use(HarrierEmbedder(settings.models.embedder_path,
                                      query_prompt=settings.models.embedder_query_prompt,
                                      model_id=settings.models.embedder_id))
            english = [query.english for query in translated]
            vectors = _Vectors(embedder, english, embedder.embed_queries(english))
            lifecycle.close()
            notify("embedding", len(jobs), len(jobs))
            results = []
            for index, (query, trace) in enumerate(zip(translated, traces), 1):
                results.append(retrieve(query, pinned, vectors, settings, trace=trace))
                notify("retrieval", index, len(jobs))
            scorer = lifecycle.use(Qwen3Reranker(settings.models.reranker_path))
            for index, ((intent, language), result, trace) in enumerate(zip(jobs, results, traces), 1):
                ranked = rerank_result(result, scorer, settings, trace=trace)
                trace.record["result_ids"] = [hit.ranks.chunk_id for hit in ranked.hits]
                candidates = trace.record["candidates"]
                records.append({"intent_id": intent.id, "language": language,
                                "answerable": intent.answerable,
                                "relevant_chunks": len(relevant[intent.id]),
                                "top_reranker_score": max((item["score"] for item in candidates["rerank"]),
                                                          default=None),
                                "metrics": {stage: metrics([item["chunk_id"] for item in candidates[source]],
                                                          relevant[intent.id])
                                            for stage, source in STAGES.items()}})
                notify("reranking", index, len(jobs))
        finally:
            lifecycle.close()
    return {"schema_version": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
            "configuration_hash": config_hash(settings), "index_id": store.index_id,
            "index_generation": pinned.store._generation().name,
            "gold_sha256": gold_hash, "route": "local", "semantics": SEMANTICS,
            "counts": {"intents": len(intents), "queries": len(jobs),
                       "answerable_intents": sum(intent.answerable for intent in intents),
                       "unanswerable_intents": sum(not intent.answerable for intent in intents),
                       "indexed_chunks": len(pinned.rows()),
                       "indexed_documents": len({row["doc_id"] for row in pinned.rows()})},
            "retrieval_config": settings.retrieval.model_dump(),
            "metrics": aggregate(records), "queries": records}
