"""Lazy, local-only harrier tokenizer adapter. No embedding model is loaded."""

from pathlib import Path
from typing import Protocol


class TokenCounter(Protocol):
    def count(self, text: str) -> int: ...


class HarrierTokenizer:
    """Use exactly the configured local tokenizer, without network fallback.

    Counts omit special tokens: they measure passage content. Model-specific
    special-token overhead remains an embedding-stage concern.
    """

    def __init__(self, path: Path):
        from transformers import AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(
            str(path), local_files_only=True, trust_remote_code=False,
        )

    def count(self, text: str) -> int:
        return len(self._tokenizer.encode(text, add_special_tokens=False, truncation=False))
