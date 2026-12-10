import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from ragshelf.cli import main
from ragshelf.config import Settings
from ragshelf.eval.gold import GoldIntent
from ragshelf.eval.retrieval import compare, metrics, relevant_chunks, run_retrieval, save_report


def intent(answerable=True):
    return GoldIntent(id="q001", type="factual", queries={"ru": "Сколько участников?",
                      "sk": "Koľko účastníkov?", "en": "How many participants?"},
                      answerable=answerable,
                      evidence=[{"doc_id": "synthetic.pdf", "pages": [2, 4]}] if answerable else [],
                      reference_answer="Twelve." if answerable else "NO_ANSWER")


def test_hand_computed_metrics_include_unretrieved_relevant_and_deduplicate():
    values = metrics(["x", "a", "a", "b"], {"a", "b", "missing"})
    assert values["recall@5"] == pytest.approx(2 / 3)
    assert values["recall@50"] == pytest.approx(2 / 3)
    assert values["mrr"] == 0.5
    assert values["ndcg@10"] == pytest.approx((1 / math.log2(3) + 1 / math.log2(4)) /
                                             (1 + 1 / math.log2(3) + 1 / math.log2(4)))


def test_cutoffs_and_empty_rankings():
    values = metrics([str(i) for i in range(60)], {"4", "9", "49", "59", "absent"})
    assert [values[f"recall@{k}"] for k in (5, 10, 50)] == [0.2, 0.4, 0.6]
    assert values["mrr"] == 0.2
    assert metrics([], {"a"}) == {"recall@5": 0, "recall@10": 0, "recall@50": 0,
                                   "mrr": 0, "ndcg@10": 0}
    assert metrics(["a"], set()) is None
    assert metrics(["a"], {"a"})["ndcg@10"] == 1


def test_page_mapping_exact_document_inclusive_span_and_unknown():
    rows = [{"id": str(i), "doc_id": doc, "page_span": span} for i, (doc, span) in enumerate([
        ("synthetic.pdf", [1, 2]), ("synthetic.pdf", [3, 4]), ("synthetic.pdf", [3, 3]),
        ("synthetic.pdf", None), ("other/synthetic.pdf", [2, 4]), ("synthetic.pdf", [5, 6])])]
    assert relevant_chunks(intent(), rows) == {"0", "1"}
    assert relevant_chunks(intent(False), rows) == set()


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    import ragshelf.embed
    import ragshelf.eval.retrieval
    import ragshelf.index
    import ragshelf.llm
    import ragshelf.models.llama_server
    import ragshelf.retrieve.rerank
    from ragshelf.llm.base import Completion, Usage

    settings = Settings(llm={"route": "local"}, paths={"eval": tmp_path, "traces": tmp_path / "traces"},
                        retrieval={"context_top_n": 1})
    gold = tmp_path / "gold.jsonl"
    gold.write_text("synthetic", encoding="utf-8")
    events = []
    rows = [{"id": str(i), "doc_id": "synthetic.pdf", "page_span": [2, 2],
             "text": "synthetic", "embedded_text": str(i), "vector": [1.0]} for i in range(12)]

    class Store:
        index_id = "a" * 64
        manifest = SimpleNamespace(embedder_id="fake", embedder_revision="v1",
                                   query_prompt_name="web_search_query", dimension=1)

        def snapshot(self): return self
        def rows(self): return rows
        def _generation(self): return Path("b" * 32)
        def dense_search(self, vector, k): return [{**row, "_distance": i} for i, row in enumerate(rows)]
        def lexical_search(self, query, k): return [(row["id"], 12 - i) for i, row in enumerate(rows)]

    class Resource:
        def __init__(self, *args, **kwargs): pass
        def load(self): events.append((type(self).__name__, "load"))
        def unload(self): events.append((type(self).__name__, "unload"))

    class Embedder(Resource):
        model_id, revision, query_prompt, dimension = "fake", "v1", "web_search_query", 1
        def embed_queries(self, queries):
            events.append(("embed", len(queries)))
            return [[1.0] for _ in queries]

    class Scorer(Resource):
        def score(self, query, passages): return [1 / (int(passage) + 1) for passage in passages]

    class Client:
        def complete(self, messages, **kwargs):
            return Completion("language: en", "fake", "local", Usage(), "stop")

    monkeypatch.setattr(ragshelf.eval.retrieval, "load_gold", lambda *a, **k: [intent(), intent(False).model_copy(update={"id": "q002"})])
    monkeypatch.setattr(ragshelf.index.IndexStore, "open_current", lambda root: Store())
    monkeypatch.setattr(ragshelf.models.llama_server, "LocalServer", Resource)
    monkeypatch.setattr(ragshelf.embed, "HarrierEmbedder", Embedder)
    monkeypatch.setattr(ragshelf.retrieve.rerank, "Qwen3Reranker", Scorer)
    # Use the actual translation parser; synthetic English-only model reply cannot
    # represent Cyrillic. Patch translator for this orchestration test only.
    from ragshelf.retrieve.translate import TranslatedQuery
    monkeypatch.setattr("ragshelf.retrieve.translate.translate_query", lambda query, client:
                        TranslatedQuery(query, "actual translated query", "en", True, "v1", "fake", "local"))
    monkeypatch.setattr(ragshelf.llm, "create_chat_client", lambda settings: Client())
    return settings, rows, events


def test_batched_real_retrieval_and_rerank_helpers_full_rankings(pipeline):
    settings, rows, events = pipeline
    report = run_retrieval(settings)
    assert report["counts"]["queries"] == 6
    assert report["counts"]["unanswerable_intents"] == 1
    for language in ("ru", "sk", "en"):
        for stage in ("dense", "bm25", "fused", "reranked"):
            assert report["metrics"][language][stage]["queries"] == 1
            assert report["metrics"][language][stage]["recall@10"] == pytest.approx(10 / 12)
    assert events == [("Resource", "load"), ("Resource", "unload"), ("Embedder", "load"),
                      ("embed", 6), ("Embedder", "unload"), ("Scorer", "load"), ("Scorer", "unload")]
    traces = [json.loads(line) for path in settings.paths.traces.glob("*.jsonl") for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(traces) == 6
    assert all(len(trace["candidates"]["rerank"]) == 12 and len(trace["result_ids"]) == 1 for trace in traces)
    assert all(record["top_reranker_score"] == 1 for record in report["queries"])
    assert all(all(value is None for value in record["metrics"].values())
               for record in report["queries"] if not record["answerable"])
    serialized = json.dumps(report)
    assert "synthetic.pdf" not in serialized and "actual translated query" not in serialized


def test_no_mapped_answerable_preflight_loads_no_models(pipeline):
    settings, rows, events = pipeline
    rows.clear()
    with pytest.raises(ValueError, match="no mapped"):
        run_retrieval(settings)
    assert not events


def test_cloud_route_refused_before_any_model_or_request(pipeline):
    settings, _, events = pipeline
    with pytest.raises(ValueError, match="local route"):
        run_retrieval(settings.model_copy(update={"llm": settings.llm.model_copy(update={"route": "cloud"})}))
    assert not events


def test_failure_cleans_owned_scorer_and_writes_content_free_error(pipeline, monkeypatch):
    settings, _, events = pipeline
    def fail(*args, **kwargs): raise RuntimeError("PRIVATE_QUERY")
    monkeypatch.setattr("ragshelf.retrieve.hybrid.rerank_result", fail)
    with pytest.raises(RuntimeError): run_retrieval(settings)
    assert events[-1] == ("Scorer", "unload")
    lines = "".join(path.read_text(encoding="utf-8") for path in settings.paths.traces.glob("*.jsonl"))
    assert "PRIVATE_QUERY" not in lines
    assert all(json.loads(line)["status"] == "error" for line in lines.splitlines())


def test_save_and_compare_population_guard(pipeline, tmp_path):
    report = run_retrieval(pipeline[0])
    saved = tmp_path / "saved.json"
    save_report(report, saved)
    output = tmp_path / "compared.json"
    save_report(report, output, saved)
    assert json.loads(output.read_text())["comparison"]["delta"]["ru"]["dense"]["mrr"] == 0
    with pytest.raises(ValueError, match="gold_sha256"):
        compare(report, {**report, "gold_sha256": "other"})


def test_cli_dispatch_and_content_free_failure(pipeline, monkeypatch, tmp_path, capsys):
    settings, _, _ = pipeline
    monkeypatch.setattr("ragshelf.config.load_settings", lambda: settings)
    assert main(["eval", "retrieval", "--output", str(tmp_path / "cli.json")]) == 0
    assert "Evaluation complete: 6 queries" in capsys.readouterr().out
    def fail(*args, **kwargs): raise RuntimeError("PRIVATE_QUERY")
    monkeypatch.setattr("ragshelf.eval.retrieval.run_retrieval", fail)
    assert main(["eval", "retrieval"]) == 1
    output = capsys.readouterr()
    assert "PRIVATE_QUERY" not in output.err
    assert "RuntimeError" in output.err
