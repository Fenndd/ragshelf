---
id: T016
title: Assemble the answer context
milestone: M4
status: review
depends_on: [T013]
area:
  - "src/ragshelf/context.py"
  - "tests/test_context.py"
  - "src/ragshelf/config.py"
  - "ragshelf.toml"
  - "tests/test_config.py"
  - "tasks/T016-context-assembly.md"
---

# T016 — Assemble the answer context

## Goal

Turn reranked chunks into a bounded, ordered, labelled context that marks document text as untrusted data.

## Sources

- [Retrieval and generation in ADR 0002](../docs/decisions/0002-pipeline-architecture.md)
- [Research §1, §5](../docs/research/reports/Production%20RAG%20architecture.md)

## Scope

In scope: Deduplicate, merge adjacent chunks of one document, enforce a token budget from configuration, order by document and position, label `[S1]…[Sn]` with title, authors, year, page, and wrap each in delimiters. Return the label→chunk map for citation checking.

Out of scope: The prompt and the model call (T017).

Dependency exemption: T013 at `80f3350` is partial only for criterion 3 (no-spill verification and CPU-path performance); this pure context assembler consumes neither open item and loads no model.

Authorized configuration extension: `src/ragshelf/config.py`, `ragshelf.toml`, and the confirmed existing `tests/test_config.py` add only a positive `ContextConfig.max_tokens` (default 4096) and `Settings.context`. This budget default is an implementation choice authorized for T016, not an ADR requirement.

## Acceptance Criteria

1. Unit tests cover dedupe, merging, budget truncation, ordering, and labels.
2. Delimiter-like text inside a chunk is escaped so a chunk cannot close its own delimiter.

## Checks

- `venv/Scripts/python.exe -m pytest tests/test_context.py`

## Open Questions

None

## Result

Implemented by the delegated tier-2 worker (GPT-6.1 Sol, medium effort). Independent review is complete with no findings at identity `854e916037a34314`; acceptance remains pending.

- `src/ragshelf/context.py` adds pure `assemble_context(hits, config, counter)`, taking committed `SearchHit` rows and an explicitly injected `TokenCounter`. Import and assembly load no model. T017 must supply the counter appropriate to the selected generation route and budget the rest of its prompt separately.
- Deduplication uses chunk IDs (first occurrence wins). Adjacent document ordinals merge in deterministic document/position order; gaps remain separate. Only a recorded overlap corroborated by matching offsets and exact text is removed. Every merged chunk's ID, document, ordinal, page span, offsets and heading path remains in `label_to_chunks` for citation validation.
- The implementation budget policy keeps a prefix of complete merged passages in document/position order, stopping at the first passage that would exceed the limit. It does not slice passages or skip ahead, and reports omitted chunk IDs. This is a conservative implementation choice, not a relevance-optimization requirement. A first passage larger than the budget produces empty context.
- Sources use `[S1]` onward with title, authors, year and page span in explicit untrusted-data delimiters. Every external field is JSON encoded with angle brackets and ampersands escaped. Full serialized text, including metadata, labels, delimiters and inter-source separators, is counted against the configured limit.
- `src/ragshelf/config.py`, `ragshelf.toml`, and `tests/test_config.py` add and verify the positive configurable token budget, default 4096, including TOML/environment precedence and existing configuration hash coverage.

Criterion 1: verified by synthetic unit tests for dedupe, exact/mismatched overlap, merging, gap preservation, budget boundaries, ordering, labels, source mapping, missing metadata and empty input. Criterion 2: verified by a meaningful delimiter-injection fixture across body, document ID, chunk ID, title, authors and heading path, with JSON round-trip checks and exactly one structural delimiter pair.

Checks: `venv/Scripts/python.exe -m pytest tests/test_context.py` — 15 passed (run with `-q`); `venv/Scripts/python.exe -m pytest tests/test_context.py tests/test_config.py -q` — 38 passed. `git diff --check` — passed. No GPU, cloud call or private library was used. No T013 performance/no-spill claim is made; model behavior under prompt injection and generation-route tokenizer integration belong to T017.
