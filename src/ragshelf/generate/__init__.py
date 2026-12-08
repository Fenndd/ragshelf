"""Grounded generation without model loading, retrieval I/O, or route selection."""

from .core import (
    AnswerResult, ContextWindowError, PromptTokenCounter, generate_answer,
    prepare_answer_context, remaining_context_budget,
)

__all__ = ["AnswerResult", "ContextWindowError", "PromptTokenCounter",
           "generate_answer", "prepare_answer_context", "remaining_context_budget"]
