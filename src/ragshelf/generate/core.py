"""Pure grounded-answer orchestration with caller-owned clients and tokenizers.

The threshold has no default: calibration is an evaluation/integration concern.
Citation validity means membership in the provided context, not verification of
the claims' semantic support. Prompts delimit untrusted data; scripted tests do
not establish real-model resistance to prompt injection.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
import json
import math
import re
from typing import TYPE_CHECKING, Protocol

from ragshelf.config import ContextConfig
from ragshelf.context import AssembledContext, ContextSource, SourceChunk, TokenCounter, assemble_context
from ragshelf.llm.base import ChatClient, Completion, Message
from ragshelf.prompts.grounded_answer import PROMPT_VERSION, build_messages

if TYPE_CHECKING:
    from ragshelf.retrieve.hybrid import SearchHit


class PromptTokenCounter(TokenCounter, Protocol):
    """Count text AND the route's full chat template, including framing tokens.

    Implementations must use the intended model tokenizer/template. Character
    counts or JSON serialization are suitable synthetic test doubles only.
    """

    def count_messages(self, messages: Sequence[Message]) -> int: ...


class ContextWindowError(ValueError):
    """Instructions, context and reserved answer cannot fit the model window."""


@dataclass(frozen=True)
class AnswerResult:
    answer: str
    citations: tuple[ContextSource, ...]
    invalid_citations: tuple[str, ...]
    abstained: bool
    abstention_reason: str | None
    completion: Completion | None
    prompt_tokens: int | None
    prompt_version: str = PROMPT_VERSION

    @property
    def citation_map(self) -> dict[str, tuple[SourceChunk, ...]]:
        """Original chunk/page/section locations, including merged members."""
        return {source.label: source.chunks for source in self.citations}


_ABSTENTIONS = {
    "en": "The available sources do not contain sufficient evidence to answer this question.",
    "ru": "В доступных источниках недостаточно данных для ответа на этот вопрос.",
    "sk": "Dostupné zdroje neobsahujú dostatok dôkazov na zodpovedanie tejto otázky.",
}
_LABEL = re.compile(r"\[S[0-9]+\]")
_EMPTY = AssembledContext("", (), 0, ())


def _count(value: int) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("Token counter must return a nonnegative integer")
    return value


def _check_limits(context_window: int, max_tokens: int) -> None:
    if (type(context_window) is not int or type(max_tokens) is not int
            or context_window < 1 or max_tokens < 1):
        raise ValueError("context_window and max_tokens must be positive integers")


def remaining_context_budget(original_query: str, original_language: str, *,
                             counter: PromptTokenCounter, context_window: int,
                             max_tokens: int) -> int:
    """Reserve the complete empty-context chat prompt and the answer allowance.

    This is an initial budget, not an additive-token assumption: the final
    assembled prompt is recounted before any client call.
    """
    _check_limits(context_window, max_tokens)
    overhead = _count(counter.count_messages(build_messages(original_query, original_language, _EMPTY)))
    remaining = context_window - max_tokens - overhead
    if remaining < 0:
        raise ContextWindowError("Question, instructions and answer allowance exceed context window")
    return remaining


def _prompt_size(messages: Sequence[Message], counter: PromptTokenCounter,
                 context_window: int, max_tokens: int) -> int:
    size = _count(counter.count_messages(messages))
    if size + max_tokens > context_window:
        raise ContextWindowError("Full chat prompt and answer allowance exceed context window")
    return size


def prepare_answer_context(hits: Iterable['SearchHit'], original_query: str,
                           original_language: str, *, context_config: ContextConfig,
                           counter: PromptTokenCounter, context_window: int,
                           max_tokens: int) -> AssembledContext:
    """Use T016's passage budget and check the final chat-template token count.

    A non-additive tokenizer can make the final prompt exceed the initial budget;
    fail explicitly rather than issue an over-window request or cut a passage.
    A zero remaining budget yields empty context without calling T016 with an
    invalid zero-token ContextConfig. The caller owns model lifecycle and routing.
    """
    remaining = remaining_context_budget(original_query, original_language,
                                         counter=counter, context_window=context_window,
                                         max_tokens=max_tokens)
    if remaining == 0:
        context = AssembledContext("", (), _count(counter.count("")),
                                   tuple(sorted({hit.chunk["id"] for hit in hits})))
    else:
        context = assemble_context(hits, ContextConfig(max_tokens=min(context_config.max_tokens,
                                                                     remaining)), counter)
    _prompt_size(build_messages(original_query, original_language, context), counter,
                 context_window, max_tokens)
    return context


def _unique(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate response key")
        result[key] = value
    return result


def generate_answer(original_query: str, original_language: str, context: AssembledContext,
                    client: ChatClient, *, best_reranker_score: float | None,
                    score_threshold: float, counter: PromptTokenCounter,
                    context_window: int, max_tokens: int,
                    abstention_text: str | None = None) -> AnswerResult:
    """Generate and validate citations, or return an explicit localized abstention.

    The caller supplies the best score for evidence retained in this context,
    never a score from a passage omitted by budgeting. Missing score fails closed.
    ru/sk/en have deterministic messages; other languages fall back to English
    unless the caller supplies localized abstention_text. Completion is the only
    source of route/model metadata; short circuits have no completion metadata.
    Endpoint errors propagate as LLMError, never masquerading as evidence failure.
    """
    _check_limits(context_window, max_tokens)
    if not math.isfinite(score_threshold):
        raise ValueError("score_threshold must be finite and explicitly calibrated by the caller")
    if best_reranker_score is not None and not math.isfinite(best_reranker_score):
        raise ValueError("best_reranker_score must be finite or None")
    fallback = abstention_text or _ABSTENTIONS.get(original_language, _ABSTENTIONS["en"])

    def abstain(reason, completion=None, size=None, invalid=()):
        return AnswerResult(fallback, (), invalid, True, reason, completion, size)

    if not context.sources or not context.text.strip():
        return abstain("empty_context")
    if best_reranker_score is None:
        return abstain("missing_score")
    if best_reranker_score < score_threshold:
        return abstain("below_threshold")
    messages = build_messages(original_query, original_language, context)
    size = _prompt_size(messages, counter, context_window, max_tokens)
    completion = client.complete(messages, max_tokens=max_tokens, temperature=0.0)
    if completion.finish_reason == "length":
        return abstain("truncated_response", completion, size)
    try:
        payload = json.loads(completion.text, object_pairs_hook=_object)
        if (not isinstance(payload, dict)
                or set(payload) != {"answer", "citations", "insufficient_evidence"}
                or not isinstance(payload["answer"], str)
                or type(payload["insufficient_evidence"]) is not bool
                or not isinstance(payload["citations"], list)
                or any(not isinstance(label, str) or not _LABEL.fullmatch(label)
                       for label in payload["citations"])):
            raise ValueError("Invalid grounded-answer schema")
    except (ValueError, TypeError, RecursionError):
        return abstain("invalid_response", completion, size)

    known = {source.label: source for source in context.sources}
    inline = _unique(_LABEL.findall(payload["answer"]))
    declared = _unique(payload["citations"])
    invalid = _unique(label for label in (*inline, *declared) if label not in known)
    if payload["insufficient_evidence"]:
        return abstain("model_insufficient_evidence", completion, size, invalid)
    answer = _LABEL.sub(lambda match: match[0] if match[0] in known else "", payload["answer"]).strip()
    cited = tuple(known[label] for label in inline if label in known)
    if not cited or not answer:
        return abstain("no_valid_citations", completion, size, invalid)
    # A declared-only label must not create false attribution. A supported inline
    # label omitted from the declared list violates the response contract.
    if any(source.label not in declared for source in cited):
        return abstain("inconsistent_citations", completion, size, invalid)
    return AnswerResult(answer, cited, invalid, False, None, completion, size)
