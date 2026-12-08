"""Local-only, explicitly loaded harrier passage and query embeddings."""

from collections.abc import Sequence
import hashlib
from pathlib import Path
from typing import Protocol

import numpy as np

from ragshelf.config import ModelsConfig
from ragshelf.models import claim, release


class Embedder(Protocol):
    dimension: int
    model_id: str
    revision: str
    query_prompt: str

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray: ...
    def embed_queries(self, texts: Sequence[str]) -> np.ndarray: ...


class _HarrierModel:
    """No import-time loading or downloads; call load, then unload in finally.

    The ownership guard covers cooperating in-process model adapters. External
    GPU processes must be stopped by their owner before loading this adapter.
    """

    def __init__(self, path: Path | None = None, *, batch_size: int = 8,
                 query_prompt: str = "web_search_query", device: str = "cuda",
                 model_id: str = "microsoft/harrier-oss-v1-0.6b"):
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        self.path = path or ModelsConfig().embedder_path
        self.batch_size = batch_size
        self.query_prompt = query_prompt
        self.device = device
        self.model_id = model_id
        self._revision = None
        self._model = None

    @property
    def revision(self) -> str:
        """Content revision of local model, tokenizer and pooling artifacts.

        Download metadata alone cannot detect edited local files. Hash once per
        adapter; model artifacts must remain immutable during that adapter's life.
        """
        if self._revision is None:
            digest = hashlib.sha256()
            files = sorted(p for p in self.path.rglob("*") if p.is_file()
                           and ".cache" not in p.relative_to(self.path).parts
                           and p.suffix in {".json", ".txt", ".safetensors", ".jinja"})
            if not files:
                raise ValueError("Local model artifacts are missing")
            for path in files:
                digest.update(path.relative_to(self.path).as_posix().encode())
                file_digest = hashlib.sha256()
                with path.open("rb") as stream:
                    while block := stream.read(1024 * 1024):
                        file_digest.update(block)
                digest.update(file_digest.digest())
            self._revision = "sha256:" + digest.hexdigest()
        return self._revision

    @property
    def dimension(self) -> int:
        return int(self._loaded().get_sentence_embedding_dimension())

    @property
    def max_tokens(self) -> int:
        return self._loaded().max_seq_length

    def _loaded(self):
        if self._model is None:
            raise RuntimeError("Load the embedder before encoding")
        return self._model

    def load(self) -> None:
        if self._model is not None:
            return
        if self.device != "cpu":
            claim(self)
        try:
            import torch
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(
                str(self.path), device=self.device, local_files_only=True,
                trust_remote_code=False, model_kwargs={"dtype": torch.bfloat16},
            )
            if self.query_prompt not in self._model.prompts:
                raise ValueError("Configured query prompt is absent from the local model")
        except Exception:
            self.unload()
            raise

    def unload(self) -> None:
        self._model = None
        release(self)

    def _encode(self, texts: Sequence[str], query: bool) -> np.ndarray:
        model = self._loaded()
        texts = list(texts)
        prompt = model.prompts[self.query_prompt] if query else ""
        # SentenceTransformer normally truncates silently. Count the exact input,
        # including prompt and tokenizer special tokens, before calling encode.
        for position, text in enumerate(texts):
            count = len(model.tokenizer.encode(prompt + text, add_special_tokens=True,
                                                truncation=False))
            if count > model.max_seq_length:
                raise ValueError(f"Input {position} has {count} tokens; model limit is {model.max_seq_length}")
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        return model.encode(texts, batch_size=self.batch_size,
                            prompt_name=self.query_prompt if query else None,
                            prompt=None if query else "", normalize_embeddings=True,
                            convert_to_numpy=True, show_progress_bar=False).astype(np.float32)

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        return self._encode(texts, False)

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray:
        return self._encode(texts, True)


class HarrierEmbedder:
    """Synchronous facade owning a single local CUDA worker process.

    Explicit unload joins this worker, releasing the CUDA context as well as
    model tensors. Inputs and vectors travel through anonymous local pipes.
    Model artifacts must remain immutable from construction through unload.
    """

    def __init__(self, path: Path | None = None, *, batch_size: int = 8,
                 query_prompt: str = "web_search_query", device: str = "cuda",
                 model_id: str = "microsoft/harrier-oss-v1-0.6b"):
        self._spec = _HarrierModel(path, batch_size=batch_size, query_prompt=query_prompt,
                                   device=device, model_id=model_id)
        self.path = self._spec.path
        self.query_prompt = query_prompt
        self.model_id = model_id
        self._worker = None
        self._info = None
        from threading import RLock
        self._lock = RLock()

    @property
    def revision(self) -> str:
        return self._spec.revision

    def _loaded(self) -> dict:
        if self._info is None:
            raise RuntimeError("Load the embedder before encoding")
        return self._info

    @property
    def dimension(self) -> int:
        return self._loaded()["dimension"]

    @property
    def max_tokens(self) -> int:
        return self._loaded()["max_tokens"]

    @property
    def dtype(self) -> str:
        return self._loaded()["dtype"]

    def load(self) -> None:
        from ragshelf.models.worker import LocalWorker
        with self._lock:
            if self._info is not None:
                return
            if self._spec.device != "cpu":
                claim(self)
            try:
                self._worker = LocalWorker("ragshelf.embed.worker")
                self._info = self._worker.request({
                    "operation": "load", "path": str(self.path),
                    "batch_size": self._spec.batch_size, "query_prompt": self.query_prompt,
                    "device": self._spec.device, "model_id": self.model_id,
                })
            except Exception as error:
                if getattr(error, "worker", None) is not None:
                    self._worker = error.worker
                self.unload()
                raise

    def unload(self) -> None:
        with self._lock:
            if self._worker is not None:
                # Keep ownership if cleanup itself fails: a second adapter must
                # not load while this worker may still be alive. unload can retry.
                self._worker.close()
            self._worker = None
            self._info = None
            release(self)

    def _encode(self, texts: Sequence[str], query: bool) -> np.ndarray:
        with self._lock:
            self._loaded()
            try:
                result = self._worker.request({"operation": "queries" if query else "passages",
                                               "texts": list(texts)})
            except ValueError:
                # Valid input rejection does not invalidate a live worker.
                raise
            except Exception:
                self.unload()
                raise
            return np.asarray(result, dtype=np.float32).reshape(-1, self.dimension)

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        return self._encode(texts, False)

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray:
        return self._encode(texts, True)
