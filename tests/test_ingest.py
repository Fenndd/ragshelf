"""Offline integration through real parse, chunk, dense and lexical stores."""

import json

import pytest

from fakes import FakeEmbedder
from ragshelf.cli import main
from ragshelf.config import ChunkingConfig, PathsConfig, Settings
from ragshelf.index import IndexStore
from ragshelf.ingest import IngestReport, ingest_library


class Counter:
    def count(self, text):
        return len(text.split())


class Embedder(FakeEmbedder):
    def __init__(self):
        super().__init__()
        self.loads = self.unloads = self.calls = 0
        self.active = False
        self.fail = False

    def load(self):
        assert not self.active
        self.active = True
        self.loads += 1

    def unload(self):
        self.active = False
        self.unloads += 1

    def embed_passages(self, texts):
        assert self.active
        self.calls += 1
        if self.fail:
            raise RuntimeError("Synthetic embedding failure")
        return super().embed_passages(texts)


@pytest.fixture
def settings(tmp_path):
    library = tmp_path / "library"
    library.mkdir()
    return Settings(paths=PathsConfig(library=library, cache=tmp_path / "cache", index=tmp_path / "index"),
                    chunking=ChunkingConfig(min_section_tokens=0, overlap_ratio=0))


def run(settings, fake):
    return ingest_library(settings, embedder=fake, counter=Counter())


def test_add_change_sidecar_delete_skip_and_single_worker(settings):
    library = settings.paths.library
    (library / "a.md").write_text("# Orchard\n\nApples grow in an orchard.")
    (library / "b.txt").write_text("Oranges grow in a citrus grove.")
    fake = Embedder()
    first = run(settings, fake)
    assert (first.added, first.updated, first.parsed, first.failed) == (2, 0, 2, 0)
    assert first.embedded == 2 and fake.loads == fake.unloads == 1
    assert set(first.timings) == {"scan", "parse", "documents", "chunks", "embed", "write"}
    assert all(t >= 0 for t in first.timings.values())
    index = IndexStore.open_current(settings.paths.index)
    initial_b = [r for r in index.rows() if r["doc_id"] == "b.txt"]
    second = run(settings, fake)
    assert (second.skipped, second.parsed, second.embedded) == (2, 0, 0)
    assert fake.loads == fake.unloads == 1
    (library / "a.md.metadata.json").write_text(json.dumps({"title": "Changed synthetic title"}))
    sidecar = run(settings, fake)
    assert (sidecar.updated, sidecar.skipped, sidecar.parsed, sidecar.embedded) == (1, 1, 0, 1)
    assert [r for r in index.rows() if r["doc_id"] == "b.txt"] == initial_b
    assert [r for r in index.rows() if r["doc_id"] == "a.md"][0]["title"] == "Changed synthetic title"
    (library / "a.md").write_text("# Harvest\n\nPears are harvested in autumn.")
    changed = run(settings, fake)
    assert (changed.updated, changed.skipped, changed.parsed) == (1, 1, 1)
    assert index.lexical_search("apples") == []
    assert index.lexical_search("pears")
    (library / "a.md").unlink()
    removed = run(settings, fake)
    assert (removed.removed, removed.skipped, removed.embedded) == (1, 1, 0)
    assert {r["doc_id"] for r in index.rows()} == {"b.txt"}
    assert index.lexical_search("pears") == []
    assert fake.loads == fake.unloads == 3


def test_configuration_change_creates_new_index_without_reparse(settings):
    (settings.paths.library / "a.txt").write_text("Apples grow in an orchard.")
    fake = Embedder()
    run(settings, fake)
    before = IndexStore.open_current(settings.paths.index).index_id
    changed = settings.model_copy(update={"chunking": settings.chunking.model_copy(update={"target_tokens": 400})})
    report = run(changed, fake)
    assert report.added == 1 and report.parsed == 0 and report.embedded == 1
    assert IndexStore.open_current(settings.paths.index).index_id != before
    loads = fake.loads
    returned = run(settings, fake)
    assert (returned.skipped, returned.failed, returned.parsed, returned.embedded) == (1, 0, 0, 0)
    assert IndexStore.open_current(settings.paths.index).index_id == before
    assert fake.loads == loads


@pytest.mark.parametrize("failed_count", [1, 2])
def test_failed_configuration_rebuild_preserves_current_and_resumes(settings, failed_count):
    for name in ("a", "b"):
        (settings.paths.library / f"{name}.txt").write_text(f"Synthetic {name} fruit orchard.")
    fake = Embedder()
    run(settings, fake)
    old = IndexStore.open_current(settings.paths.index)
    old_rows = old.rows()
    changed = settings.model_copy(update={"chunking": settings.chunking.model_copy(update={"target_tokens": 400})})
    sidecars = [settings.paths.library / f"{name}.txt.metadata.json" for name in ("a", "b")[:failed_count]]
    for sidecar in sidecars:
        sidecar.write_text("invalid JSON")
    loads = fake.loads
    failed = run(changed, fake)
    assert failed.failed == failed_count and failed.added == 2 - failed_count
    assert IndexStore.open_current(settings.paths.index).index_id == old.index_id
    assert IndexStore.open_current(settings.paths.index).rows() == old_rows
    assert fake.loads == loads + int(failed_count < 2)
    for sidecar in sidecars:
        sidecar.write_text(json.dumps({"title": "Repaired synthetic metadata"}))
    retry = run(changed, fake)
    assert retry.failed == 0 and retry.skipped == 2 - failed_count
    assert retry.parsed == 0 and retry.embedded == failed_count
    rebuilt = IndexStore.open_current(settings.paths.index)
    assert rebuilt.index_id != old.index_id
    assert {row["doc_id"] for row in rebuilt.rows()} == {"a.txt", "b.txt"}


def test_write_failure_during_rebuild_preserves_current(settings, monkeypatch):
    for name in ("a", "b"):
        (settings.paths.library / f"{name}.txt").write_text(f"Synthetic {name} fruit orchard.")
    fake = Embedder()
    run(settings, fake)
    old = IndexStore.open_current(settings.paths.index)
    changed = settings.model_copy(update={"chunking": settings.chunking.model_copy(update={"target_tokens": 400})})
    original = IndexStore.upsert
    calls = []
    def fail_second(self, *args, **kwargs):
        calls.append(self.index_id)
        assert IndexStore.open_current(settings.paths.index).index_id == old.index_id
        if len(calls) == 2:
            raise OSError("Synthetic write failure")
        return original(self, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(IndexStore, "upsert", fail_second)
        with pytest.raises(OSError, match="Synthetic"):
            run(changed, fake)
    assert IndexStore.open_current(settings.paths.index).index_id == old.index_id
    assert run(changed, fake).failed == 0
    assert IndexStore.open_current(settings.paths.index).index_id != old.index_id


def test_nonempty_all_failed_first_build_has_no_active_index(settings):
    (settings.paths.library / "bad.txt").write_bytes(b"\xff")
    fake = Embedder()
    assert run(settings, fake).failed == 1
    assert not (settings.paths.index / "current").exists()
    assert fake.loads == 0


def test_failed_embedding_keeps_previous_snapshot_and_unloads(settings):
    source = settings.paths.library / "a.txt"
    source.write_text("Apples grow in an orchard.")
    fake = Embedder()
    run(settings, fake)
    store = IndexStore.open_current(settings.paths.index)
    before = store.rows()
    source.write_text("Pears grow on another tree.")
    fake.fail = True
    with pytest.raises(RuntimeError, match="Synthetic"):
        run(settings, fake)
    assert fake.loads == fake.unloads == 2 and store.rows() == before
    assert not (settings.paths.index / ".ingest.lock").exists()
    fake.fail = False
    assert run(settings, fake).updated == 1


def test_parse_failure_retains_old_chunks_and_recovers(settings):
    source = settings.paths.library / "a.txt"
    source.write_text("Apples grow in an orchard.")
    fake = Embedder()
    run(settings, fake)
    before = IndexStore.open_current(settings.paths.index).rows()
    source.write_bytes(b"\xff")
    report = run(settings, fake)
    assert report.failed == 1 and report.removed == 0 and report.embedded == 0
    assert IndexStore.open_current(settings.paths.index).rows() == before


def test_empty_library_publishes_without_model_and_removes_last_document(settings):
    fake = Embedder()
    assert run(settings, fake).failed == 0
    assert IndexStore.open_current(settings.paths.index).rows() == []
    assert fake.loads == 0
    initial = IndexStore.open_current(settings.paths.index).index_id
    changed = settings.model_copy(update={"chunking": settings.chunking.model_copy(update={"target_tokens": 400})})
    assert run(changed, fake).failed == 0
    assert IndexStore.open_current(settings.paths.index).index_id != initial
    assert fake.loads == 0
    source = settings.paths.library / "a.txt"
    source.write_text("Apples grow in an orchard.")
    run(settings, fake)
    source.unlink()
    assert run(settings, fake).removed == 1
    assert IndexStore.open_current(settings.paths.index).rows() == []
    assert fake.loads == 1


def test_ingest_cli_reports_content_free_totals(monkeypatch, capsys):
    monkeypatch.setattr("ragshelf.ingest.ingest_library", lambda _: IngestReport(added=2, parsed=1, embedded=3))
    assert main(["ingest"]) == 0
    assert "2 added" in capsys.readouterr().out
    def fail(_):
        raise ValueError("Private synthetic text must not be printed")
    monkeypatch.setattr("ragshelf.ingest.ingest_library", fail)
    assert main(["ingest"]) == 1
    assert "Private" not in capsys.readouterr().err
