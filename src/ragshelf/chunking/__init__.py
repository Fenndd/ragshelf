"""Structure-aware chunks, counted with the embedder tokenizer, without model loads.

Body serialization is the ordered block texts joined by two newlines (including
headings, excluding Document.references). ``start``/``end`` address that exact
serialization; ``overlap_chars`` records the duplicated prefix of a chunk.
Token limits apply to ``text``; ``embedded_token_count`` also measures its
heading prefix for the embedding stage's input budget.
"""

from .core import CHUNKER_VERSION, Chunk, ChunkingError, chunk_document, document_body
from .tokenizer import HarrierTokenizer, TokenCounter
from .report import format_chunk_stats

__all__ = ["CHUNKER_VERSION", "Chunk", "ChunkingError", "HarrierTokenizer", "TokenCounter",
           "chunk_document", "document_body", "format_chunk_stats"]
