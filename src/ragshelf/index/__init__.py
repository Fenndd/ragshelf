"""Versioned dense and lexical snapshots with atomic paired publication.

Each mutation rebuilds a generation before replacing HEAD. Readers pin HEAD for
each operation. Old generations remain available; compaction is a later concern.
Only one writer per index root is supported (enforced by an exclusive lock file).
"""

from collections.abc import Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import numpy as np

from ragshelf.chunking import Chunk
from ragshelf.documents import Metadata
from ragshelf.embed import Embedder

BM25_TOKENIZER = {"lower": True, "stopwords": [], "token_pattern": r"(?u)\b\w+\b"}


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _atomic_text(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


@dataclass(frozen=True)
class IndexManifest:
    embedder_id: str
    embedder_revision: str
    dimension: int
    query_prompt_name: str
    chunker_version: str
    chunker_parameters: dict
    parser_version: str
    configuration_hash: str
    bm25_tokenizer: dict
    format_version: int = 1

    def __post_init__(self):
        if self.dimension < 1:
            raise ValueError("Manifest dimension must be positive")
        if self.bm25_tokenizer != BM25_TOKENIZER:
            raise ValueError("Unsupported BM25 tokenizer configuration")

    @property
    def index_id(self) -> str:
        return hashlib.sha256(_json(asdict(self)).encode()).hexdigest()


class IndexStore:
    """Store chunk metadata, float32 vectors and BM25 over embedded_text.

    Construct with a complete manifest; open_current reuses the active manifest.
    Publication happens only after a successful upsert/delete, including an empty
    upsert. Publication selects current by default; activate_on_publish=False
    defers that selection until activate(). A failed rebuild leaves the published
    generation untouched. Failed/stale
    lock files need operator inspection; they are never removed speculatively.
    """

    def __init__(self, root: Path, manifest: IndexManifest, *, activate_on_publish: bool = True):
        self.root = Path(root)
        self.activate_on_publish = activate_on_publish
        # Isolate nested dictionaries from caller mutation.
        self._manifest_json = _json(asdict(manifest))
        self.index_id = manifest.index_id
        self.path = self.root / self.index_id
        self.dimension = manifest.dimension

    @property
    def manifest(self) -> IndexManifest:
        return IndexManifest(**json.loads(self._manifest_json))

    @classmethod
    def open_current(cls, root: Path):
        root = Path(root)
        index_id = (root / "current").read_text(encoding="utf-8").strip()
        if len(index_id) != 64 or any(c not in "0123456789abcdef" for c in index_id):
            raise ValueError("Invalid current index ID")
        manifest = IndexManifest(**json.loads((root / index_id / "manifest.json").read_text(encoding="utf-8")))
        if manifest.index_id != index_id:
            raise ValueError("Manifest does not match current index ID")
        return cls(root, manifest)

    @contextmanager
    def _writer(self):
        if hasattr(self, "_snapshot_generation"):
            raise RuntimeError("Index snapshot is read only")
        self.root.mkdir(parents=True, exist_ok=True)
        lock = self.root / ".writer.lock"
        try:
            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise RuntimeError("Index writer lock exists; inspect active writers before retrying") from None
        try:
            os.close(descriptor)
            yield
        finally:
            lock.unlink()

    def _generation(self) -> Path | None:
        if hasattr(self, "_snapshot_generation"):
            return self._snapshot_generation
        head = self.path / "HEAD"
        if not head.exists():
            return None
        name = head.read_text(encoding="utf-8").strip()
        if len(name) != 32 or any(c not in "0123456789abcdef" for c in name):
            raise ValueError("Invalid generation ID")
        return self.path / "generations" / name

    def snapshot(self):
        """Return a read-only view pinned to the current published generation."""
        view = IndexStore(self.root, self.manifest)
        view._snapshot_generation = self._generation()
        return view

    def rows(self) -> list[dict]:
        import lancedb
        generation = self._generation()
        if generation is None:
            return []
        return lancedb.connect(str(generation / "dense")).open_table("chunks").to_arrow().to_pylist()

    def upsert(self, doc_id: str, chunks: Sequence[Chunk], embedder: Embedder,
               metadata: Metadata = Metadata()) -> None:
        chunks = list(chunks)
        if any(chunk.doc_id != doc_id for chunk in chunks):
            raise ValueError("All chunks must belong to the supplied doc_id")
        if len({chunk.id for chunk in chunks}) != len(chunks):
            raise ValueError("Duplicate chunk IDs")
        if embedder.dimension != self.dimension:
            raise ValueError("Embedder dimension does not match the manifest")
        manifest = self.manifest
        if (embedder.model_id, embedder.revision, embedder.query_prompt) != (
            manifest.embedder_id, manifest.embedder_revision, manifest.query_prompt_name
        ):
            raise ValueError("Embedder identity does not match the manifest")
        vectors = np.asarray(embedder.embed_passages([c.embedded_text for c in chunks]), dtype=np.float32)
        if vectors.shape != (len(chunks), self.dimension) or not np.isfinite(vectors).all():
            raise ValueError("Embedder returned invalid vectors")
        additions = [{**asdict(chunk), **asdict(metadata), "vector": vector.tolist()}
                     for chunk, vector in zip(chunks, vectors)]
        # Sources are a document concern, not a retrieval column.
        for row in additions:
            row.pop("sources")
        with self._writer():
            rows = [r for r in self.rows() if r["doc_id"] != doc_id] + additions
            if len({r["id"] for r in rows}) != len(rows):
                raise ValueError("Chunk IDs collide across documents")
            self._publish(rows)

    def delete(self, doc_id: str) -> None:
        with self._writer():
            self._publish([r for r in self.rows() if r["doc_id"] != doc_id])

    def activate(self) -> None:
        """Atomically select this published version, even without new mutations.

        Ingestion defers activation until its complete requested build succeeds.
        Publication within an already active version stays atomic per document;
        this is not a transaction rolling back a whole ingestion batch.
        """
        with self._writer():
            generation = self._generation()
            if generation is None or not generation.is_dir():
                raise ValueError("Cannot activate an unpublished index")
            if (self.path / "manifest.json").read_text(encoding="utf-8") != self._manifest_json:
                raise ValueError("Cannot activate a mismatched manifest")
            self._activate()

    def _activate(self) -> None:
        current = self.root / "current"
        if not current.exists() or current.read_text(encoding="utf-8").strip() != self.index_id:
            _atomic_text(current, self.index_id)

    def _schema(self):
        import pyarrow as pa
        return pa.schema([
            ("id", pa.string()), ("doc_id", pa.string()), ("ordinal", pa.int64()),
            ("text", pa.string()), ("embedded_text", pa.string()),
            ("heading_path", pa.list_(pa.string())), ("page_span", pa.list_(pa.int64())),
            ("block_types", pa.list_(pa.string())), ("token_count", pa.int64()),
            ("embedded_token_count", pa.int64()), ("oversized", pa.bool_()),
            ("start", pa.int64()), ("end", pa.int64()), ("overlap_chars", pa.int64()),
            ("section_key", pa.string()), ("local_ordinal", pa.int64()),
            ("title", pa.string()), ("authors", pa.list_(pa.string())),
            ("year", pa.int64()), ("doi", pa.string()), ("language", pa.string()),
            ("vector", pa.list_(pa.float32(), self.dimension)),
        ])

    def _publish(self, rows: list[dict]) -> None:
        import bm25s
        import lancedb
        import pyarrow as pa
        rows.sort(key=lambda r: (r["doc_id"], r["ordinal"], r["id"]))
        self.path.mkdir(parents=True, exist_ok=True)
        manifest_path = self.path / "manifest.json"
        if manifest_path.exists() and manifest_path.read_text(encoding="utf-8") != self._manifest_json:
            raise ValueError("Existing manifest does not match")
        generation = self.path / "generations" / uuid4().hex
        generation.mkdir(parents=True)
        lancedb.connect(str(generation / "dense")).create_table(
            "chunks", data=pa.Table.from_pylist(rows, schema=self._schema()))
        ids = [row["id"] for row in rows]
        (generation / "chunk_ids.json").write_text(_json(ids), encoding="utf-8")
        if rows:
            tokens = bm25s.tokenize([r["embedded_text"] for r in rows],
                                   **BM25_TOKENIZER, show_progress=False)
            # bm25s cannot build an all-empty vocabulary. Persist an explicit
            # empty-index marker, keeping all real chunk IDs without fake terms.
            if tokens.vocab:
                lexical = bm25s.BM25()
                lexical.index(tokens, show_progress=False)
                lexical.save(str(generation / "bm25"), show_progress=False)
            else:
                (generation / "bm25-empty.json").write_text("{}", encoding="utf-8")
        _atomic_text(manifest_path, self._manifest_json)
        _atomic_text(self.path / "HEAD", generation.name)
        if self.activate_on_publish:
            self._activate()

    def dense_search(self, vector: Sequence[float], k: int = 10) -> list[dict]:
        import lancedb
        vector = np.asarray(vector, dtype=np.float32)
        if vector.shape != (self.dimension,) or not np.isfinite(vector).all() or k < 1:
            raise ValueError("Invalid search vector or k")
        generation = self._generation()
        if generation is None:
            return []
        table = lancedb.connect(str(generation / "dense")).open_table("chunks")
        if table.count_rows() == 0:
            return []
        return table.search(vector).distance_type("cosine").limit(k).to_list()

    def lexical_search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        import bm25s
        if k < 1:
            raise ValueError("k must be positive")
        generation = self._generation()
        if generation is None:
            return []
        ids = json.loads((generation / "chunk_ids.json").read_text(encoding="utf-8"))
        if not ids or (generation / "bm25-empty.json").exists():
            return []
        lexical = bm25s.BM25.load(str(generation / "bm25"), show_progress=False)
        tokens = bm25s.tokenize([query], **BM25_TOKENIZER, show_progress=False)
        indices, scores = lexical.retrieve(tokens, k=min(k, len(ids)), show_progress=False)
        return [(ids[int(i)], float(s)) for i, s in zip(indices[0], scores[0]) if s > 0]
