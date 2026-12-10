---
id: T015
title: Evaluate retrieval and record the baseline
milestone: M3
status: review
depends_on: [T010, T014]
area:
  - "src/ragshelf/eval/**"
  - "src/ragshelf/cli.py"
  - "tests/eval/**"
  - "docs/evaluation/**"
---

# T015 — Evaluate retrieval and record the baseline

## Goal

Measure retrieval per stage on the gold set and record the first baseline.

## Sources

- [Evaluation in ADR 0002](../docs/decisions/0002-pipeline-architecture.md)
- [Research §4](../docs/research/reports/Production%20RAG%20architecture.md)

## Scope

In scope: `ragshelf eval retrieval`: runs every gold query (each language), maps chunks to labelled document/page spans, computes recall@50 before reranking and recall@5/10, MRR, nDCG@10 for dense, BM25, fused, reranked; results saved with configuration hash and index ID; comparison against a saved baseline. Baseline and observations in `docs/evaluation/baseline.md` (metrics only, no document text).

Out of scope: Tuning parameters (follow-up tasks based on the baseline).

## Acceptance Criteria

1. Metric functions are unit-tested on hand-computed examples.
2. A full run produces per-stage, per-language metrics.
3. `docs/evaluation/baseline.md` records the numbers, configuration hash, and index ID.

## Checks

- `venv/Scripts/python.exe -m pytest tests/eval`
- `venv/Scripts/ragshelf.exe eval retrieval`

## Open Questions

None

## Result

Implemented `ragshelf eval retrieval` with standard binary chunk metrics using the
gold document/physical-page overlap mapping. Recall uses all relevant indexed
chunks as its denominator, including unretrieved chunks; unanswerable intents run
through all stages but do not enter relevance averages. Full reranked rankings
are evaluated before context truncation. The command saves configuration, index
and gold hashes, metric semantics, per-query calibration inputs and aggregate
metrics, and supports population-guarded comparison against a saved baseline.
See [the evaluator contract](../docs/evaluation/retrieval.md).

Acceptance criteria:

1. **Verified** — hand-computed metric tests cover missing relevant chunks,
   duplicates, cutoffs, binary ideal DCG, empty rankings and unanswerables.
   Fake integration tests cover the actual retrieval/reranking helpers,
   unmapped-answerable preflight, complete rerank rankings, cleanup, comparison
   and content-free CLI errors: `52 passed` for
   `venv/Scripts/python.exe -m pytest tests/eval tests/test_cli.py -q`.
2. **Verified** — the full local-route CLI run completed all 69 intents in ru,
   sk and en (207 queries, all four stages). The 58 answerable intents contribute
   to each per-language/stage mean; 11 unanswerable intents are counted
   separately. The existing 21-document, 2155-chunk index ID and generation still
   matched the pinned values afterward. All 207 traces reported success;
   post-run process inspection found zero owned model-worker/server processes.
   Run command: `$env:RAGSHELF_LLM__ROUTE='local'; venv/Scripts/ragshelf.exe eval retrieval --output data/eval/retrieval-baseline-local.json`.
3. **Verified** — [baseline.md](../docs/evaluation/baseline.md) records all
   per-stage/language numbers, their denominators, configuration hash, index ID,
   generation, gold-file hash, observations and limitations. Full-precision
   metrics and the 207-row T017 score/answerability calibration export remain
   in ignored `data/eval/`; actual translations and full candidates remain in
   private local traces. No answerability threshold was selected.

The full default fast suite passed: `898 passed, 3 deselected` with
`venv/Scripts/python.exe -m pytest -q`. The full baseline exercised real local
translation, embedding and reranking; its trace-covered batch took 918.6 seconds.
This verifies the functional evaluation path and does not resolve T013's open
performance criterion. The default cloud translation route was not evaluated.
Page-derived chunk relevance can include unrelated text on the same page, and
chunking changes alter metric denominators.

Changed files: `src/ragshelf/eval/retrieval.py`, `src/ragshelf/cli.py`,
`tests/eval/test_retrieval.py`, `docs/evaluation/retrieval.md`,
`docs/evaluation/baseline.md` and this task. Delegated to the Tier 2 working-default
executor. Implementation and artifact review/acceptance are coordinated by the
orchestrator. Independent source review has no findings at identity `8c6b1592cd078f19`; explicit additional baseline artifact review verified all 60 metric cells, hashes, schemas and populations with no findings. No project acceptance is claimed here.
