"""Incremental library ingestion; parsing and embedding run as separate batches.

Receipts are written only after successful index publication. An interrupted
batch can safely repeat work; a receipt never causes unpublished chunks to skip.
No credentials or cloud clients are used here.
"""

from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.metadata import version
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from ragshelf.chunking import CHUNKER_VERSION, HarrierTokenizer, chunk_document
from ragshelf.config import Settings, apply_environment, config_hash
from ragshelf.documents.loader import load_bundle
from ragshelf.documents.metadata import sidecar_path
from ragshelf.embed import HarrierEmbedder
from ragshelf.index import BM25_TOKENIZER, IndexManifest, IndexStore
from ragshelf.parse import content_hash, parse_library, scan_library
from ragshelf.parse.pipeline import TEXT_DESCRIPTOR


def _hash(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode()).hexdigest()


def _save(path: Path, value) -> None:
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


@contextmanager
def _batch_lock(root: Path):
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".ingest.lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError("Ingest lock exists; inspect active ingestion before retrying") from None
    try:
        os.close(descriptor)
        yield
    finally:
        lock.unlink()


@dataclass
class IngestReport:
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0
    parsed: int = 0
    embedded: int = 0  # chunks, not documents
    failed: int = 0
    timings: dict[str, float] = field(default_factory=dict)


class _Vectors:
    """The store validates identity and consumes already computed vectors."""

    def __init__(self, embedder, chunks, vectors, dimension):
        self.model_id, self.revision = embedder.model_id, embedder.revision
        self.query_prompt, self.dimension = embedder.query_prompt, dimension
        self.texts = [chunk.embedded_text for chunk in chunks]
        self.vectors = vectors

    def embed_passages(self, texts):
        if list(texts) != self.texts:
            raise ValueError("Prepared vectors do not match chunks")
        return self.vectors


def ingest_library(settings: Settings, *, embedder=None, counter=None, backend=None) -> IngestReport:
    """Scan/cache all originals, then build/embed only documents needing updates.

    Optional adapters support offline integration checks. One owned embedder is
    loaded once for the changed batch and always unloaded before index writes.
    Source/sidecar changes during a batch reject publication for that document.
    Empty documents fail explicitly rather than claiming successful indexing.
    """
    apply_environment(settings)
    with _batch_lock(settings.paths.index):
        return _ingest(settings, embedder=embedder, counter=counter, backend=backend)


def _ingest(settings, *, embedder, counter, backend):
    report = IngestReport()
    started = perf_counter()
    sources = scan_library(settings.paths.library)
    report.timings["scan"] = perf_counter() - started
    started = perf_counter()
    parsed = parse_library(settings, backend=backend)
    report.parsed, report.failed = parsed.parsed, parsed.failed
    report.timings["parse"] = perf_counter() - started
    # Never infer removals from a partial or changing scan.
    if [(s.doc_id, s.content_hash) for s in sources] != [
        (o.source.doc_id, o.source.content_hash) for o in parsed.outcomes
    ]:
        raise RuntimeError("Library changed between scans")

    embedder = embedder or HarrierEmbedder(settings.models.embedder_path,
        model_id=settings.models.embedder_id, query_prompt=settings.models.embedder_query_prompt)
    # Harrier's configured pooling dimension is available without a GPU load.
    # For injected adapters the dimension is already known.
    if isinstance(embedder, HarrierEmbedder):
        pooling = json.loads((settings.models.embedder_path / "1_Pooling" / "config.json").read_text())
        dimension = pooling["word_embedding_dimension"] * sum(
            bool(v) for k, v in pooling.items() if k.startswith("pooling_mode_") and isinstance(v, bool))
    else:
        dimension = embedder.dimension
    manifest = IndexManifest(embedder.model_id, embedder.revision, dimension,
        embedder.query_prompt, CHUNKER_VERSION, settings.chunking.model_dump(),
        _hash({"mineru": version("mineru"), "docvortex": version("docvortex"),
               "text": TEXT_DESCRIPTOR, "tier": settings.models.parser_tier}),
        config_hash(settings), BM25_TOKENIZER)
    store = IndexStore(settings.paths.index, manifest, activate_on_publish=False)
    state_path = store.path / "ingest-state.json"
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("version") != 1 or not isinstance(state.get("documents"), dict):
            raise ValueError("Invalid ingestion receipt")
        previous = state["documents"]
    else:
        previous = {}
    existing = {}
    for row in store.rows():
        existing.setdefault(row["doc_id"], []).append(row["id"])

    def fingerprint(outcome):
        sidecar = sidecar_path(outcome.source.path)
        return _hash({"version": 1, "source": content_hash(outcome.source.path),
            "sidecar": content_hash(sidecar) if sidecar.exists() else None,
            "bundle": content_hash(outcome.cache_path / "manifest.json"),
            "index": manifest.index_id})

    prepared = []
    next_state = dict(previous)
    report.timings["documents"] = report.timings["chunks"] = 0.0
    for outcome in parsed.outcomes:
        if outcome.status == "failed":
            continue
        try:
            identity = fingerprint(outcome)
            old = previous.get(outcome.source.doc_id, {})
            if old.get("fingerprint") == identity and sorted(old.get("chunks", [])) == sorted(
                existing.get(outcome.source.doc_id, [])) and old.get("chunks"):
                report.skipped += 1
                continue
            started = perf_counter()
            document = load_bundle(outcome.source, outcome.cache_path)
            report.timings["documents"] += perf_counter() - started
            started = perf_counter()
            if counter is None:
                counter = HarrierTokenizer(settings.models.embedder_path)
            chunks = chunk_document(document, settings.chunking, counter)
            if not chunks:
                raise ValueError("Document has no indexable chunks")
            report.timings["chunks"] += perf_counter() - started
            if identity != fingerprint(outcome) or content_hash(outcome.source.path) != outcome.source.content_hash:
                raise RuntimeError("Document inputs changed")
            prepared.append((outcome, identity, document, chunks))
        except Exception:
            # Third-party errors may contain private text. Only count failures.
            report.failed += 1

    started = perf_counter()
    vectors = []
    if prepared:
        try:
            embedder.load()
            if embedder.dimension != dimension:
                raise ValueError("Local pooling dimension differs from loaded embedder")
            for _, _, _, chunks in prepared:
                vectors.append(_Vectors(embedder, chunks,
                    embedder.embed_passages([c.embedded_text for c in chunks]), dimension))
        finally:
            embedder.unload()
    report.timings["embed"] = perf_counter() - started
    started = perf_counter()
    # Recheck the complete inventory before any removals or publications.
    if [(s.doc_id, s.content_hash) for s in scan_library(settings.paths.library)] != [
        (s.doc_id, s.content_hash) for s in sources
    ]:
        raise RuntimeError("Library changed during ingestion")
    for (outcome, identity, document, chunks), cached in zip(prepared, vectors):
        if fingerprint(outcome) != identity:
            report.failed += 1
            continue
        store.upsert(document.doc_id, chunks, cached, document.metadata)
        next_state[document.doc_id] = {"fingerprint": identity, "chunks": [c.id for c in chunks]}
        report.embedded += len(chunks)
        if document.doc_id in existing or document.doc_id in previous:
            report.updated += 1
        else:
            report.added += 1
    present = {source.doc_id for source in sources}
    for doc_id in sorted((set(previous) | set(existing)) - present):
        store.delete(doc_id)
        next_state.pop(doc_id, None)
        report.removed += 1
    if not (store.path / "HEAD").exists():
        # Publish an empty library without loading an embedding model.
        store.delete("")
    _save(state_path, {"version": 1, "documents": next_state})
    if report.failed == 0:
        # Also required for a skip-only return to an existing version. Failed
        # rebuilds retain their resumable candidate without replacing current.
        store.activate()
    report.timings["write"] = perf_counter() - started
    return report
