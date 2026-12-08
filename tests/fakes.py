"""Test doubles for the pipeline's interfaces. No network, no models."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from ragshelf.llm.base import Completion, LLMError, Message, Route, Usage


class FakeReranker:
    """Lexical overlap fraction, with stable equal-score behavior in rerank()."""

    def load(self):
        pass

    def unload(self):
        pass

    def score(self, query, passages):
        import re
        terms = set(re.findall(r"\w+", query.casefold()))
        return [len(terms & set(re.findall(r"\w+", text.casefold()))) / max(1, len(terms))
                for text in passages]


@dataclass
class FakeEmbedder:
    """Stable unit vectors derived from UTF-8 bytes, independent of hash seed."""

    dimension: int = 8
    model_id: str = "fake"
    revision: str = "test-revision"
    query_prompt: str = "web_search_query"

    def embed_passages(self, texts):
        import hashlib
        import numpy as np
        vectors = []
        for text in texts:
            digest = hashlib.shake_256(text.encode("utf-8")).digest(self.dimension)
            vector = np.frombuffer(digest, dtype=np.uint8).astype(np.float32) + 1
            vectors.append(vector / np.linalg.norm(vector))
        return np.asarray(vectors, dtype=np.float32).reshape(-1, self.dimension)

    def embed_queries(self, texts):
        return self.embed_passages(texts)


@dataclass
class ChatCall:
    messages: list[Message]
    max_tokens: int
    temperature: float


@dataclass
class ScriptedChatClient:
    """A `ChatClient` that replays a script and records what it was asked.

    Each script item is either the answer text or an exception to raise.
    Asking for more answers than the script holds raises `LLMError`.
    """

    script: Sequence[str | Exception] = ()
    model: str = "fake-model"
    route: Route = "cloud"
    calls: list[ChatCall] = field(default_factory=list)

    def complete(
        self, messages: Sequence[Message], max_tokens: int, temperature: float
    ) -> Completion:
        self.calls.append(ChatCall(list(messages), max_tokens, temperature))
        if len(self.calls) > len(self.script):
            raise LLMError("ScriptedChatClient: the script has no more answers")
        item = self.script[len(self.calls) - 1]
        if isinstance(item, Exception):
            raise item
        prompt_tokens = sum(len(message["content"].split()) for message in messages)
        completion_tokens = len(item.split())
        return Completion(
            text=item,
            model=self.model,
            route=self.route,
            usage=Usage(prompt_tokens, completion_tokens, prompt_tokens + completion_tokens),
        )
