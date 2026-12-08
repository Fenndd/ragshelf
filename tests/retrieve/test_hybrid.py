import pytest

from fakes import FakeEmbedder, ScriptedChatClient
from ragshelf.chunking import Chunk
from ragshelf.config import RetrievalConfig, Settings
from ragshelf.index import BM25_TOKENIZER, IndexManifest, IndexStore
from ragshelf.retrieve.hybrid import retrieve, search
from ragshelf.retrieve.translate import TranslationError, translate_query


def make_store(tmp_path):
    manifest = IndexManifest('fake', 'test-revision', 8, 'web_search_query', '1', {}, 'test', 'test', BM25_TOKENIZER)
    store = IndexStore(tmp_path, manifest)
    for ordinal, text in enumerate(['apples orchard', 'neural networks', 'citrus harvest']):
        chunk = Chunk(str(ordinal), f'{ordinal}.txt', ordinal, text, text, ('Fruit',), (1, 2),
                      ('paragraph',), 2, 2, False, 0, len(text))
        store.upsert(chunk.doc_id, [chunk], FakeEmbedder())
    return store


class SemanticFake(FakeEmbedder):
    def embed_queries(self, texts):
        assert texts == ['apples']
        return self.embed_passages(['neural networks'])


def test_union_contains_dense_only_and_lexical_only_and_uses_english(tmp_path):
    store = make_store(tmp_path)
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    translated = translate_query('яблоки', ScriptedChatClient(['language: ru\ntranslation: apples']))
    settings = Settings(retrieval=RetrievalConfig(dense_top_k=1, lexical_top_k=1, rrf_k=4))
    result = retrieve(translated, store, SemanticFake(), settings)
    assert [h.ranks.chunk_id for h in result.hits] == ['0', '1']
    assert [(h.ranks.dense_rank, h.ranks.lexical_rank) for h in result.hits] == [(None, 1), (1, None)]
    assert all(h.ranks.score == .2 for h in result.hits)
    assert result.hits[0].chunk['page_span'] == [1, 2]
    assert result.hits[0].chunk['doc_id'] == '0.txt'
    assert 'vector' not in result.hits[0].chunk
    assert before == {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}


@pytest.mark.parametrize('field,value', [('model_id','wrong'), ('revision','wrong'), ('dimension',3), ('query_prompt','wrong')])
def test_reject_incompatible_embedder(tmp_path, field, value):
    fake = FakeEmbedder()
    setattr(fake, field, value)
    query = translate_query('apples', ScriptedChatClient(['language: en']))
    with pytest.raises(ValueError, match='manifest'):
        retrieve(query, make_store(tmp_path), fake, Settings())


def test_empty_store_and_missing_lexical_results(tmp_path):
    store = make_store(tmp_path)
    query = translate_query('absentvocabulary', ScriptedChatClient(['language: en']))
    hits = retrieve(query, store, FakeEmbedder(), Settings()).hits
    assert len(hits) == 3
    assert all(h.ranks.lexical_rank is None for h in hits)
    for row in store.rows():
        store.delete(row['doc_id'])
    assert retrieve(query, store, FakeEmbedder(), Settings()).hits == ()


def test_search_lifecycle_on_success_and_failure(tmp_path, monkeypatch):
    import ragshelf.retrieve.hybrid as hybrid
    store = make_store(tmp_path)
    settings = Settings(paths={'index': tmp_path})
    calls = []
    class ManagedFake(SemanticFake):
        def __init__(self, *args, **kwargs):
            super().__init__()
        def load(self):
            calls.append('load')
        def unload(self):
            calls.append('unload')
    monkeypatch.setattr(hybrid, 'HarrierEmbedder', ManagedFake)
    from fakes import FakeReranker
    monkeypatch.setattr(hybrid, 'Qwen3Reranker', lambda *args: FakeReranker())
    result = search('яблоки', settings, ScriptedChatClient(['language: ru\ntranslation: apples']))
    assert result.query.language == 'ru' and len(result.hits) == 3
    assert calls == ['load', 'unload']
    def fail(*args, **kwargs):
        raise RuntimeError('synthetic retrieval failure')
    monkeypatch.setattr(hybrid, 'retrieve', fail)
    with pytest.raises(RuntimeError):
        search('apples', settings, ScriptedChatClient(['language: en']))
    assert calls == ['load', 'unload', 'load', 'unload']


def test_cli_results_and_private_failure_are_formatted(monkeypatch, capsys, tmp_path):
    from ragshelf.cli import main
    import ragshelf.retrieve.hybrid as hybrid
    query = translate_query('apples', ScriptedChatClient(['language: en']))
    result = retrieve(query, make_store(tmp_path), FakeEmbedder(), Settings())
    monkeypatch.setattr(hybrid, 'search', lambda *args, **kwargs: result)
    assert main(['search', 'apples']) == 0
    output = capsys.readouterr().out
    assert 'document=0.txt page=1-2' in output
    assert all(label in output for label in ('chunk=', 'dense_rank=', 'lexical_rank=', 'fused_rank='))
    def fail(*args, **kwargs):
        raise RuntimeError('private query or source text')
    monkeypatch.setattr(hybrid, 'search', fail)
    assert main(['search', 'apples']) == 1
    captured = capsys.readouterr()
    assert 'RuntimeError' in captured.err and 'private' not in captured.err


def test_backend_limits_and_equal_scores_use_id_ranks(tmp_path, monkeypatch):
    store = make_store(tmp_path)
    observed = []
    def dense(self, vector, k):
        observed.append(('dense', k))
        return [{'id': '1', '_distance': .5}, {'id': '0', '_distance': .5}]
    def lexical(self, query, k):
        observed.append(('lexical', k, query))
        return [('1', 1.), ('0', 1.)]
    monkeypatch.setattr(IndexStore, 'dense_search', dense)
    monkeypatch.setattr(IndexStore, 'lexical_search', lexical)
    query = translate_query('apples', ScriptedChatClient(['language: en']))
    result = retrieve(query, store, FakeEmbedder(), Settings(retrieval={'dense_top_k': 2, 'lexical_top_k': 2}))
    assert observed == [('dense', 2), ('lexical', 2, 'apples')]
    assert [(h.ranks.chunk_id, h.ranks.dense_rank, h.ranks.lexical_rank) for h in result.hits] == [('0', 1, 1), ('1', 2, 2)]


def test_translation_failure_does_not_load_embedder_and_load_failure_unloads(tmp_path, monkeypatch):
    import ragshelf.retrieve.hybrid as hybrid
    make_store(tmp_path)
    calls = []
    class FailingEmbedder:
        def __init__(self, *args, **kwargs):
            calls.append('construct')
        def load(self):
            calls.append('load')
            raise RuntimeError('load failure')
        def unload(self):
            calls.append('unload')
    monkeypatch.setattr(hybrid, 'HarrierEmbedder', FailingEmbedder)
    settings = Settings(paths={'index': tmp_path})
    with pytest.raises(TranslationError):
        search('apples', settings, ScriptedChatClient(['invalid']))
    assert calls == []
    with pytest.raises(RuntimeError, match='load failure'):
        search('apples', settings, ScriptedChatClient(['language: en']))
    assert calls == ['construct', 'load', 'unload']


def test_rerank_depth_top_n_provenance_and_english(tmp_path):
    from ragshelf.retrieve.hybrid import rerank_result
    from fakes import FakeReranker
    query = translate_query('яблоки', ScriptedChatClient(['language: ru\ntranslation: apples']))
    settings = Settings(retrieval={'rerank_depth': 2, 'context_top_n': 1})
    result = retrieve(query, make_store(tmp_path), FakeEmbedder(), settings)
    class Observed(FakeReranker):
        def score(self, query, passages):
            assert query == 'apples' and len(passages) == 2
            return [.1, .9]
    ranked = rerank_result(result, Observed(), settings)
    assert len(ranked.hits) == 1
    assert ranked.hits[0].ranks == result.hits[1].ranks
    assert ranked.hits[0].fused_rank == 2
    assert ranked.hits[0].reranker_score == .9


@pytest.mark.parametrize('settings_route,client_route', [('local', None), ('local', 'local'),
                                                        ('cloud', 'local'), ('local', 'cloud')])
def test_local_search_stops_server_before_embedding_and_reranker_failure_unloads(tmp_path, monkeypatch, settings_route, client_route):
    import ragshelf.retrieve.hybrid as hybrid
    from fakes import FakeReranker
    make_store(tmp_path)
    calls = []
    class Server:
        def __init__(self, *args):
            pass
        def load(self):
            calls.append('server-load')
        def unload(self):
            calls.append('server-unload')
    class Embedding(FakeEmbedder):
        def __init__(self, *args, **kwargs):
            super().__init__()
        def load(self):
            calls.append('embed-load')
        def unload(self):
            calls.append('embed-unload')
    class Scorer(FakeReranker):
        def __init__(self, *args):
            pass
        def load(self):
            calls.append('rerank-load')
        def unload(self):
            calls.append('rerank-unload')
        def score(self, query, passages):
            raise RuntimeError('synthetic reranker failure')
    monkeypatch.setattr(hybrid, 'LocalServer', Server)
    monkeypatch.setattr(hybrid, 'HarrierEmbedder', Embedding)
    monkeypatch.setattr(hybrid, 'Qwen3Reranker', Scorer)
    monkeypatch.setattr('ragshelf.llm.create_chat_client', lambda settings: ScriptedChatClient(['language: en']))
    with pytest.raises(RuntimeError, match='synthetic'):
        search('apples', Settings(paths={'index': tmp_path}, llm={'route': settings_route}),
               ScriptedChatClient(['language: en'], route=client_route) if client_route else None)
    expected_server = ['server-load', 'server-unload'] if (client_route or settings_route) == 'local' else []
    assert calls == expected_server + ['embed-load', 'embed-unload', 'rerank-load', 'rerank-unload']


@pytest.mark.parametrize('route', ['cloud', 'local'])
def test_complete_only_injected_client_preserves_protocol_and_owns_transport(tmp_path, monkeypatch, route):
    import ragshelf.retrieve.hybrid as hybrid
    from fakes import FakeReranker
    make_store(tmp_path)
    events = []
    class CompleteOnly:
        def __init__(self):
            self.script = ScriptedChatClient(['language: en'])
        def complete(self, *args, **kwargs):
            return self.script.complete(*args, **kwargs)
    class Embedding(FakeEmbedder):
        def __init__(self, *args, **kwargs):
            super().__init__()
        def load(self):
            events.append('load')
        def unload(self):
            events.append('unload')
    client = CompleteOnly()
    monkeypatch.setattr(hybrid, 'LocalServer', lambda *args: pytest.fail('injected client owns transport'))
    monkeypatch.setattr(hybrid, 'HarrierEmbedder', Embedding)
    monkeypatch.setattr(hybrid, 'Qwen3Reranker', lambda *args: FakeReranker())
    result = search('apples', Settings(paths={'index': tmp_path}, llm={'route': route}), client)
    assert result.hits and len(client.script.calls) == 1
    assert events == ['load', 'unload']
