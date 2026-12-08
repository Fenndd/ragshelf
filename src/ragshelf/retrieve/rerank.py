"""Local Qwen3 relevance scoring and deterministic top-N selection."""

from collections.abc import Sequence
from dataclasses import dataclass
import math
from pathlib import Path
from threading import RLock
from typing import Protocol

from ragshelf.config import ModelsConfig
from ragshelf.models import claim, release


class Reranker(Protocol):
    def score(self, query: str, passages: Sequence[str]) -> Sequence[float]: ...


@dataclass(frozen=True)
class RankedPassage:
    index: int
    score: float


def rerank(query: str, passages: Sequence[str], scorer: Reranker, *, top_n: int) -> list[RankedPassage]:
    """Keep input order for equal relevance; accept only finite sigmoid scores."""
    if top_n < 1:
        raise ValueError("top_n must be positive")
    if not passages:
        return []
    scores = list(scorer.score(query, passages))
    if len(scores) != len(passages) or any(not math.isfinite(s) or not 0 <= s <= 1 for s in scores):
        raise ValueError("Reranker must return one finite 0-1 score per passage")
    return sorted((RankedPassage(i, float(s)) for i, s in enumerate(scores)),
                  key=lambda item: (-item.score, item.index))[:top_n]


class Qwen3Reranker:
    """Explicitly owned local worker; unload also releases the CUDA context."""

    def __init__(self, path: Path | None = None, *, device: str = "cuda", batch_size: int = 8):
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        self.path = path or ModelsConfig().reranker_path
        self.device, self.batch_size = device, batch_size
        self._worker = None
        self._info = None
        self._lock = RLock()

    @property
    def dtype(self):
        if self._info is None:
            raise RuntimeError("Load the reranker before scoring")
        return self._info["dtype"]

    def load(self):
        from ragshelf.models.worker import LocalWorker
        with self._lock:
            if self._info is not None:
                return
            if self.device != "cpu":
                claim(self)
            try:
                self._worker = LocalWorker("ragshelf.models.reranker_worker")
                self._info = self._worker.request({"operation": "load", "path": str(self.path),
                                                   "device": self.device, "batch_size": self.batch_size})
            except Exception as error:
                if getattr(error, "worker", None) is not None:
                    self._worker = error.worker
                self.unload()
                raise

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        with self._lock:
            if self._info is None:
                raise RuntimeError("Load the reranker before scoring")
            if not passages:
                return []
            try:
                return self._worker.request({"operation": "score", "query": query, "passages": list(passages)})
            except Exception:
                self.unload()
                raise

    def unload(self):
        with self._lock:
            if self._worker is not None:
                self._worker.close()
            self._worker = self._info = None
            release(self)
