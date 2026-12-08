from dataclasses import replace

import numpy as np
import pytest

from fakes import FakeEmbedder
from ragshelf.chunking import Chunk
from ragshelf.documents import Metadata
from ragshelf.index import BM25_TOKENIZER, IndexManifest, IndexStore


def manifest(**overrides):
    return IndexManifest(**({
        "embedder_id": "fake", "embedder_revision": "test-revision", "dimension": 8,
        "query_prompt_name": "web_search_query", "chunker_version": "1",
        "chunker_parameters": {"max_tokens": 800}, "parser_version": "test-parser",
        "configuration_hash": "test-config-hash", "bm25_tokenizer": BM25_TOKENIZER,
    } | overrides))


def chunk(doc="a.txt", text="apples orchard", ordinal=0):
    return Chunk(f"{doc}#{ordinal}-{text}", doc, ordinal, text, "Fruit > " + text,
                 ("Fruit",), (1, 2), ("paragraph",), 2, 4, False, 0, len(text))


def test_replace_delete_reopen_and_matching_ids(tmp_path):
    store = IndexStore(tmp_path, manifest())
    fake = FakeEmbedder()
    apple, other = chunk(), chunk("b.txt", "oranges citrus")
    store.upsert(apple.doc_id, [apple], fake, Metadata(title="Fruit", authors=("A",), year=2020))
    store.upsert(other.doc_id, [other], fake)
    store.upsert(apple.doc_id, [apple], fake)
    reopened = IndexStore.open_current(tmp_path)
    assert {row["id"] for row in reopened.rows()} == {apple.id, other.id}
    assert reopened.dense_search(fake.embed_queries([apple.embedded_text])[0], 1)[0]["id"] == apple.id
    assert reopened.lexical_search("orchard")[0][0] == apple.id
    replacement = chunk(text="pears harvest")
    reopened.upsert(apple.doc_id, [replacement], fake)
    assert reopened.lexical_search("orchard") == []
    assert {r["id"] for r in reopened.rows()} == {replacement.id, other.id}
    reopened.delete(apple.doc_id)
    assert [r["id"] for r in reopened.rows()] == [other.id]
    assert reopened.lexical_search("harvest") == []
    reopened.delete(other.doc_id)
    assert reopened.rows() == reopened.lexical_search("oranges") == []
    assert reopened.dense_search(np.ones(8)) == []


@pytest.mark.parametrize("field,value", [
    ("embedder_revision", "revision-2"), ("dimension", 16),
    ("query_prompt_name", "different"), ("chunker_version", "2"),
    ("chunker_parameters", {"max_tokens": 600}), ("parser_version", "new"),
    ("configuration_hash", "other"), ("embedder_id", "other"),
])
def test_manifest_changes_create_new_directory(tmp_path, field, value):
    first = IndexStore(tmp_path, manifest())
    first.upsert("a.txt", [chunk()], FakeEmbedder())
    second = IndexStore(tmp_path, replace(manifest(), **{field: value}))
    assert second.path != first.path
    second.upsert("empty", [], FakeEmbedder(second.dimension,
                  second.manifest.embedder_id, second.manifest.embedder_revision,
                  second.manifest.query_prompt_name))
    assert first.rows()[0]["id"] == chunk().id
    assert second.rows() == []
    assert IndexStore.open_current(tmp_path).index_id == second.index_id


def test_failed_rebuild_keeps_both_old_indexes(tmp_path, monkeypatch):
    import bm25s
    store = IndexStore(tmp_path, manifest())
    store.upsert("a.txt", [chunk()], FakeEmbedder())
    head = (store.path / "HEAD").read_text()
    def fail(*args, **kwargs):
        raise OSError("synthetic save failure")
    monkeypatch.setattr(bm25s.BM25, "save", fail)
    with pytest.raises(OSError):
        store.upsert("a.txt", [chunk(text="replacement")], FakeEmbedder())
    assert (store.path / "HEAD").read_text() == head
    assert store.rows()[0]["id"] == chunk().id
    assert store.lexical_search("orchard")[0][0] == chunk().id


def test_invalid_inputs_and_writer_lock(tmp_path):
    store = IndexStore(tmp_path, manifest())
    for chunks in ([chunk(), chunk()], [chunk("wrong")]):
        with pytest.raises(ValueError):
            store.upsert("a.txt", chunks, FakeEmbedder())
    with pytest.raises(ValueError):
        store.upsert("a.txt", [chunk()], FakeEmbedder(3))
    with pytest.raises(ValueError, match="identity"):
        store.upsert("a.txt", [chunk()], FakeEmbedder(model_id="different-model"))
    (tmp_path / ".writer.lock").touch()
    with pytest.raises(RuntimeError, match="writer lock"):
        store.delete("a.txt")
    assert not (tmp_path / "current").exists()


def test_empty_vocabulary_has_no_artificial_terms_and_keeps_real_ids(tmp_path):
    store = IndexStore(tmp_path, manifest())
    punctuation = replace(chunk(text="!!!"), embedded_text="!!!")
    store.upsert("a.txt", [punctuation], FakeEmbedder())
    reopened = IndexStore.open_current(tmp_path)
    assert [r["id"] for r in reopened.rows()] == [punctuation.id]
    assert reopened.lexical_search("ragshelfemptytoken") == []
    assert reopened.lexical_search("ordinary query") == []
    assert reopened.lexical_search("!!!") == []
    real = chunk("b.txt", text="ragshelfemptytoken orchard")
    reopened.upsert("b.txt", [real], FakeEmbedder())
    reopened = IndexStore.open_current(tmp_path)
    assert {r["id"] for r in reopened.rows()} == {punctuation.id, real.id}
    assert [id for id, _ in reopened.lexical_search("ragshelfemptytoken")] == [real.id]


def test_deferred_publication_and_explicit_reactivation(tmp_path):
    first = IndexStore(tmp_path, manifest())
    first.upsert("a.txt", [chunk()], FakeEmbedder())
    second = IndexStore(tmp_path, manifest(configuration_hash="other"), activate_on_publish=False)
    second.upsert("b.txt", [chunk("b.txt")], FakeEmbedder())
    assert IndexStore.open_current(tmp_path).index_id == first.index_id
    assert len(second.rows()) == 1
    second.activate()
    assert IndexStore.open_current(tmp_path).index_id == second.index_id
    first.activate()
    assert IndexStore.open_current(tmp_path).index_id == first.index_id
    second.delete("b.txt")
    assert IndexStore.open_current(tmp_path).index_id == first.index_id
    second.activate()
    assert IndexStore.open_current(tmp_path).rows() == []


def test_cannot_activate_unpublished_or_mismatched_version(tmp_path):
    store = IndexStore(tmp_path, manifest(), activate_on_publish=False)
    with pytest.raises(ValueError, match="unpublished"):
        store.activate()
    assert not (tmp_path / "current").exists()
    store.delete("")
    (store.path / "manifest.json").write_text("{}")
    with pytest.raises(ValueError, match="mismatched"):
        store.activate()
    assert not (tmp_path / "current").exists()


def test_snapshot_pins_all_reads_and_rejects_writes(tmp_path):
    store = IndexStore(tmp_path, manifest())
    fake = FakeEmbedder()
    original = chunk()
    store.upsert(original.doc_id, [original], fake)
    view = store.snapshot()
    store.upsert(original.doc_id, [chunk(text='replacement')], fake)
    assert view.rows()[0]['id'] == original.id
    assert view.lexical_search('orchard')[0][0] == original.id
    assert view.dense_search(fake.embed_queries(['orchard'])[0])[0]['id'] == original.id
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    for mutation in (lambda: view.delete(original.doc_id), lambda: view.activate(),
                     lambda: view.upsert(original.doc_id, [], fake)):
        with pytest.raises(RuntimeError, match='read only'):
            mutation()
    assert before == {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    assert view.snapshot().rows()[0]['id'] == original.id
