"""Search tracing against an owned synthetic index; no model or network calls."""

from datetime import datetime
import json

import pytest

from fakes import FakeEmbedder, FakeReranker, ScriptedChatClient
from ragshelf.chunking import Chunk
from ragshelf.cli import main
from ragshelf.config import Settings, config_hash, load_secrets
from ragshelf.index import BM25_TOKENIZER, IndexManifest, IndexStore
from ragshelf.retrieve.hybrid import search


@pytest.fixture
def harness(tmp_path, monkeypatch):
    import ragshelf.retrieve.hybrid as hybrid

    settings = Settings(paths={"index": tmp_path / "index", "traces": tmp_path / "traces"},
                        retrieval={"rerank_depth": 10, "context_top_n": 2})
    manifest = IndexManifest("fake", "test-revision", 8, "web_search_query", "1", {},
                             "test", "synthetic", BM25_TOKENIZER)
    store = IndexStore(settings.paths.index, manifest)
    chunks = [Chunk(f"chunk-{i:02}", "synthetic.txt", i, f"apples orchard {i}",
                    f"apples orchard {i}", ("Fruit",), (1, 2), ("paragraph",),
                    3, 3, False, 0, 20) for i in range(12)]
    store.upsert("synthetic.txt", chunks, FakeEmbedder())

    class ManagedEmbedder(FakeEmbedder):
        def __init__(self, *args, **kwargs):
            super().__init__()

        def load(self):
            pass

        def unload(self):
            pass

    monkeypatch.setattr(hybrid, "HarrierEmbedder", ManagedEmbedder)
    monkeypatch.setattr(hybrid, "Qwen3Reranker", lambda *args: FakeReranker())
    monkeypatch.setattr("ragshelf.config.load_settings", lambda: settings)
    monkeypatch.setattr("ragshelf.llm.create_chat_client", lambda settings: ScriptedChatClient(
        ["language: ru\ntranslation: apples"]))
    return settings, store


def records(settings):
    files = list(settings.paths.traces.glob("*.jsonl"))
    lines = [line for path in files for line in path.read_text(encoding="utf-8").splitlines()]
    return files, [json.loads(line) for line in lines]


def test_real_cli_appends_one_complete_unicode_record_and_retains_all_candidates(harness, capsys, monkeypatch):
    settings, store = harness
    key = "dummy-key-that-must-never-be-traced"
    monkeypatch.setenv("DEEPSEEK_API_KEY", key)
    assert load_secrets().deepseek_api_key.get_secret_value() == key
    assert main(["search", "яблоки 🍎"]) == 0
    assert "Results: 2" in capsys.readouterr().out
    files, lines = records(settings)
    assert len(files) == len(lines) == 1
    record = lines[0]
    timestamp = datetime.fromisoformat(record["timestamp"])
    assert timestamp.utcoffset().total_seconds() == 0
    assert files[0].name == f"{timestamp:%Y-%m-%d}.jsonl"
    assert record["configuration_hash"] == config_hash(settings)
    assert record["index_id"] == store.index_id
    assert record["query"] == {"original": "яблоки 🍎", "english": "apples",
                                "language": "ru", "translated": True}
    candidates = record["candidates"]
    assert {stage: len(items) for stage, items in candidates.items()} == {
        "dense": 12, "lexical": 12, "fusion": 12, "rerank": 10}
    snapshot = store.snapshot()
    expected_dense = sorted(snapshot.dense_search(FakeEmbedder().embed_queries(["apples"])[0], 100),
                            key=lambda item: (item["_distance"], item["id"]))
    expected_lexical = sorted(snapshot.lexical_search("apples", 100), key=lambda item: (-item[1], item[0]))
    assert candidates["dense"] == [{"chunk_id": item["id"], "rank": rank, "score": item["_distance"]}
                                   for rank, item in enumerate(expected_dense, 1)]
    assert candidates["lexical"] == [{"chunk_id": item[0], "rank": rank, "score": item[1]}
                                     for rank, item in enumerate(expected_lexical, 1)]
    dense_ranks = {item["chunk_id"]: item["rank"] for item in candidates["dense"]}
    lexical_ranks = {item["chunk_id"]: item["rank"] for item in candidates["lexical"]}
    for rank, item in enumerate(candidates["fusion"], 1):
        assert item["rank"] == rank
        assert item["dense_rank"] == dense_ranks[item["chunk_id"]]
        assert item["lexical_rank"] == lexical_ranks[item["chunk_id"]]
        assert item["score"] == pytest.approx(1 / (60 + item["dense_rank"]) + 1 / (60 + item["lexical_rank"]))
    assert all(item["score"] == 1 for item in candidates["rerank"])
    assert record["result_ids"] == [item["chunk_id"] for item in candidates["rerank"][:2]]
    assert record["status"] == "ok" and record["error_type"] is None
    latency = record["latency_seconds"]
    assert all(stage in latency for stage in ("translation", "query_embedding", "dense", "lexical", "fusion", "rerank"))
    assert all(value >= 0 for value in latency.values())
    assert latency["total"] >= sum(value for stage, value in latency.items() if stage != "total")
    assert all(latency[stage] > 0 for stage in ("translation", "dense", "lexical", "rerank", "total"))
    raw = files[0].read_text(encoding="utf-8")
    assert "яблоки 🍎" in raw
    assert all(forbidden not in raw for forbidden in (key, "api_key", "base_url", "embedded_text", "apples orchard"))
    assert main(["search", "яблоки"]) == 0
    capsys.readouterr()
    assert len(records(settings)[1]) == 2


def test_no_trace_flag_never_touches_trace_directory(harness, capsys):
    settings, _ = harness
    # A file at the configured directory would make even mkdir fail.
    settings.paths.traces.write_text("untouched", encoding="utf-8")
    assert main(["search", "яблоки", "--no-trace"]) == 0
    capsys.readouterr()
    assert settings.paths.traces.read_text(encoding="utf-8") == "untouched"


def test_rerank_trace_keeps_scores_and_fused_provenance_after_top_n(harness, monkeypatch):
    settings, _ = harness

    class Scorer(FakeReranker):
        def score(self, query, passages):
            assert query == "apples" and len(passages) == 10
            return [index / 10 for index in range(len(passages))]

    monkeypatch.setattr("ragshelf.retrieve.hybrid.Qwen3Reranker", lambda *args: Scorer())
    result = search("apples", settings, ScriptedChatClient(["language: en"]))
    record = records(settings)[1][0]
    fusion = record["candidates"]["fusion"]
    reranked = record["candidates"]["rerank"]
    assert reranked == [{"chunk_id": fusion[index]["chunk_id"], "rank": rank,
                         "score": index / 10, "fused_rank": index + 1}
                        for rank, index in enumerate(range(9, -1, -1), 1)]
    assert len(result.hits) == 2
    assert [hit.reranker_score for hit in result.hits] == [.9, .8]
    assert record["result_ids"] == [hit.ranks.chunk_id for hit in result.hits]


@pytest.mark.parametrize("failure", ["index", "translation", "rerank"])
def test_failed_cli_search_is_one_safe_partial_record(harness, monkeypatch, capsys, failure):
    settings, _ = harness
    private = "dummy-secret-private-exception"

    def fail(*args, **kwargs):
        raise RuntimeError(private)

    if failure == "index":
        monkeypatch.setattr(IndexStore, "open_current", fail)
    elif failure == "translation":
        monkeypatch.setattr("ragshelf.retrieve.hybrid.translate_query", fail)
    else:
        monkeypatch.setattr(FakeReranker, "score", fail)
    assert main(["search", "яблоки"]) == 1
    output = capsys.readouterr()
    assert "RuntimeError" in output.err and private not in output.err
    files, lines = records(settings)
    assert len(lines) == 1
    record = lines[0]
    assert record["status"] == "error" and record["error_type"] == "RuntimeError"
    assert private not in files[0].read_text(encoding="utf-8")
    assert record["latency_seconds"][{"index": "index_open", "translation": "translation", "rerank": "rerank"}[failure]] >= 0
    assert record["result_ids"] == []
    if failure == "rerank":
        assert len(record["candidates"]["fusion"]) == 12
    else:
        assert all(not items for items in record["candidates"].values())


def test_no_trace_failure_stays_disabled(harness, monkeypatch, capsys):
    settings, _ = harness
    monkeypatch.setattr("ragshelf.llm.create_chat_client", lambda settings: ScriptedChatClient(["invalid"]))
    assert main(["search", "яблоки", "--no-trace"]) == 1
    capsys.readouterr()
    assert not settings.paths.traces.exists()


def test_trace_io_failure_is_reported_without_private_path(harness, capsys):
    settings, _ = harness
    settings.paths.traces.write_text("untouched", encoding="utf-8")
    assert main(["search", "яблоки"]) == 1
    output = capsys.readouterr()
    assert "FileExistsError" in output.err
    assert str(settings.paths.traces) not in output.err


def test_empty_index_records_empty_candidates_without_loading_reranker(harness, monkeypatch):
    settings, _ = harness
    store = IndexStore.open_current(settings.paths.index)
    store.delete("synthetic.txt")
    monkeypatch.setattr("ragshelf.retrieve.hybrid.Qwen3Reranker", lambda *args: pytest.fail("empty index"))
    assert not search("apples", settings, ScriptedChatClient(["language: en"])).hits
    record = records(settings)[1][0]
    assert all(not items for items in record["candidates"].values())
    assert record["query"]["english"] == "apples"
    assert record["status"] == "ok"


def test_stage_timings_measure_work_not_record_construction(harness, monkeypatch):
    import ragshelf.retrieve.hybrid as hybrid

    settings, _ = harness
    now = [1000.0]
    monkeypatch.setattr("ragshelf.trace.perf_counter", lambda: now[0])

    class TimedClient(ScriptedChatClient):
        def complete(self, *args, **kwargs):
            now[0] += 3
            return super().complete(*args, **kwargs)

    class TimedEmbedder(FakeEmbedder):
        def __init__(self, *args, **kwargs):
            super().__init__()

        def load(self):
            now[0] += 5

        def embed_queries(self, texts):
            now[0] += 7
            return super().embed_queries(texts)

        def unload(self):
            now[0] += 11

    class TimedScorer(FakeReranker):
        def load(self):
            now[0] += 13

        def score(self, *args):
            now[0] += 17
            return super().score(*args)

        def unload(self):
            now[0] += 19

    monkeypatch.setattr(hybrid, "HarrierEmbedder", TimedEmbedder)
    monkeypatch.setattr(hybrid, "Qwen3Reranker", lambda *args: TimedScorer())
    search("apples", settings, TimedClient(["language: en"]))
    timings = records(settings)[1][0]["latency_seconds"]
    assert {stage: timings[stage] for stage in ("translation", "embedding_load", "query_embedding",
                                               "embedding_unload", "reranker_load", "rerank", "cleanup", "total")} == {
        "translation": 3, "embedding_load": 5, "query_embedding": 7, "embedding_unload": 11,
        "reranker_load": 13, "rerank": 17, "cleanup": 19, "total": 75}
