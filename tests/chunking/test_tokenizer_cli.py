"""Tokenizer-only smoke test and content-free CLI behavior on synthetic data."""

import pytest

from ragshelf.config import load_settings
from ragshelf.chunking import HarrierTokenizer, chunk_document, document_body
from ragshelf.cli import main
from ragshelf.documents import Block, Document, Metadata


def test_real_local_tokenizer_preserves_multilingual_body():
    settings = load_settings()
    if not (settings.models.embedder_path / "tokenizer.json").is_file():
        pytest.skip("Local harrier tokenizer is not installed")
    tokenizer = HarrierTokenizer(settings.models.embedder_path)
    assert tokenizer.count("A synthetic passage.") == 4
    doc = Document("synthetic.md", "fake", Metadata(), (
        Block("paragraph", "English. Slovenský text. Русский текст. 中文。 " * 150, 1),))
    chunks = chunk_document(doc, settings.chunking, tokenizer)
    assert len(chunks) > 1
    assert all(c.token_count == tokenizer.count(c.text) <= settings.chunking.max_tokens for c in chunks)
    assert "".join(c.text[c.overlap_chars:] for c in chunks) == document_body(doc)


def test_tokenizer_load_is_local_only_and_has_no_model_load(monkeypatch, tmp_path):
    import transformers
    calls = []
    class Fake:
        def encode(self, text, **kwargs):
            calls.append(kwargs)
            return [1, 2]
    def load(path, **kwargs):
        assert path == str(tmp_path)
        assert kwargs == {"local_files_only": True, "trust_remote_code": False}
        return Fake()
    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", load)
    assert HarrierTokenizer(tmp_path).count("test") == 2
    assert calls == [{"add_special_tokens": False, "truncation": False}]


def test_cli_chunks_prints_only_statistics(monkeypatch, capsys):
    import ragshelf.documents as documents
    import ragshelf.chunking as chunking
    class FakeCounter:
        def __init__(self, path): pass
        def count(self, text): return len(text)
    monkeypatch.setattr(chunking, "HarrierTokenizer", FakeCounter)
    monkeypatch.setattr(documents, "find_source", lambda *a: object())
    monkeypatch.setattr(documents, "load_source", lambda *a: Document(
        "private-name", "fake", Metadata(title="Private title"), (Block("paragraph", "Private body", 1),)))
    assert main(["inspect", "synthetic.md", "--chunks"]) == 0
    output = capsys.readouterr()
    assert "Chunks: 1" in output.out
    assert "Private" not in output.out and "private-name" not in output.out
    assert not output.err


def test_cli_chunks_errors_do_not_quote_third_party_messages(monkeypatch, capsys):
    import ragshelf.chunking as chunking
    def fail(path):
        raise RuntimeError("Private text")
    monkeypatch.setattr(chunking, "HarrierTokenizer", fail)
    assert main(["inspect", "synthetic.md", "--chunks"]) == 1
    assert "Private" not in capsys.readouterr().err
