---
id: T012
title: Add hybrid retrieval with RRF and the search command
milestone: M3
status: review
depends_on: [T009, T011]
area:
  - "src/ragshelf/retrieve/hybrid.py"
  - "src/ragshelf/retrieve/fusion.py"
  - "src/ragshelf/cli.py"
  - "tests/retrieve/test_fusion.py"
  - "tests/retrieve/test_hybrid.py"
  - "src/ragshelf/index/__init__.py"
  - "tests/index/test_store.py"
  - "tests/test_cli.py"
---

# T012 — Add hybrid retrieval with RRF and the search command

## Goal

Retrieve candidates from dense and BM25 indexes and fuse them by rank.

## Sources

- [Retrieval in ADR 0002](../docs/decisions/0002-pipeline-architecture.md)
- [Research §1](../docs/research/reports/Production%20RAG%20architecture.md)

## Scope

In scope: Dense top-k with the query prompt and BM25 top-k over the current index, fused with RRF (k from configuration); `ragshelf search "<query>"` translates, retrieves, fuses, and prints chunk, document, page, and per-stage ranks.

Out of scope: Reranking (T013), tracing (T014).

## Acceptance Criteria

1. Fusion unit tests: known rank lists produce the expected order; ties and missing items handled.
2. Hybrid test with the fake embedder returns chunks found by only one retriever.
3. `ragshelf search` with a ru, sk, and en query returns results with document and page.

## Checks

- `venv/Scripts/python.exe -m pytest tests/retrieve`
- `venv/Scripts/ragshelf.exe search "..."` in three languages.

## Open Questions

None

## Result

Implemented translation → dense/BM25 retrieval → reciprocal rank fusion and the
installed `search` command. Results include chunk text and ID, document ID, page
span (or explicit unknown), dense/BM25 ranks, fused rank and RRF score. The library
retains both query forms and translation provenance for later stages. Reranking
and tracing remain assigned to T013/T014.

The orchestrator approved extending the implementation area to the index store
and its tests for a public read-only `snapshot()` API, and to the existing CLI
tests to remove obsolete search-placeholder assertions. A snapshot pins metadata,
dense and lexical reads to one published generation; writer operations reject
snapshot mutation. Ordinary store publication behavior is unchanged.

Retrieval checks embedder ID, artifact revision, dimension and query prompt against
the active manifest before encoding. It requests configured backend top-k values,
sorts returned equal scores by chunk ID, and applies one-based RRF using configured
k. Missing candidates contribute zero; equal fused scores sort by chunk ID.
Membership of an equal-score tie crossing a backend cutoff follows the backend.
Metadata currently uses the existing all-rows API; candidate retrieval stays
bounded by configured limits. Search unloads the embedder worker in `finally`.
The local translation server remains externally managed until T013; the real
verification used an owned CPU-only server with GPU harrier in separate workers.

Verification (2026-12-08):

- Targeted retrieval, index and CLI tests: **158 passed**.
- Full default offline suite: **818 passed, 2 slow tests deselected**.
- Installed `venv/Scripts/ragshelf.exe search` with public ru/sk/en queries:
  **175 results per language**, each with document, known page span and ranks;
  the local model detected all three expected languages. All **214 index file
  hashes remained unchanged**. Private document text and metadata were captured
  only inside the ignored local verification harness, never returned to the
  development assistant. No cloud requests were made.
- `git diff --check`: passed.

Content-free local evidence: `.agent-local/t012/real-cli-summary.json`, final
Russian rerun `.agent-local/t012/real-cli-ru.json`, and the temporary verification
harness `.agent-local/t012/verify_cli.py`. Real-model results establish execution
and citation-field presence, not retrieval quality on the later labelled gold set.
Independent review completed with no findings at identity `28d0233d73d9d8d9`.
Acceptance remains pending; no commit is made by the executor.
