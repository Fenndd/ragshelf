---
id: T014
title: Trace every query
milestone: M3
status: review
depends_on: [T013]
area:
  - "src/ragshelf/trace.py"
  - "src/ragshelf/retrieve/**"
  - "src/ragshelf/cli.py"
  - "tests/test_trace.py"
  - "docs/data-layout.md"
---

# T014 — Trace every query

## Goal

Record each search as one local JSONL line so retrieval behavior can be inspected and evaluated.

## Sources

- [Evaluation and tracing in ADR 0002](../docs/decisions/0002-pipeline-architecture.md)
- [Research §5](../docs/research/reports/Production%20RAG%20architecture.md)

## Scope

In scope: Trace record: timestamp, configuration hash, index ID, original and translated query, candidate IDs and scores per stage, reranker scores, per-stage latency; later tasks add context IDs, prompt version, model, route, answer, citations, abstention. Written to `data/traces/YYYY-MM-DD.jsonl`; `--no-trace` flag.

Out of scope: A trace viewer.

T013 partial dependency exemption: trace format and recording consume its verified functional reranking/lifecycle behavior, not its open no-spill proof or CPU full-path performance benchmark.

Authorized narrow test-area extension: adapt the existing `tests/retrieve/test_hybrid.py` search/retrieve stubs to accept optional keyword arguments; their assertions remain unchanged. New tracing behavior is tested in `tests/test_trace.py`.

## Acceptance Criteria

1. One `ragshelf search` appends exactly one valid JSON line with all listed fields.
2. No secret appears in traces (test with a dummy key).
3. docs/data-layout.md documents `data/traces/`.

## Checks

- `venv/Scripts/python.exe -m pytest tests/test_trace.py`
- Run `search` and inspect the new line.

## Open Questions

None

## Result

Implemented by a tier 2 executor (GPT-6.1 Sol, medium effort). `src/ragshelf/trace.py` writes one explicitly allowlisted UTF-8 JSONL record per library/CLI search attempt. `retrieve/hybrid.py` supplies the original/English query, index identity, raw dense/BM25 scores, full fusion provenance, every scored reranking candidate before top-N truncation, returned IDs, and monotonic stage timings. `cli.py` exposes `--no-trace`; failures retain only their exception type and completed measurements. `docs/data-layout.md` documents the schema, score meanings, retention, timing boundaries and failure behavior.

1. **Verified:** `tests/test_trace.py` invokes the real `ragshelf.cli.main(["search", ...])` dispatch and real hybrid search over a newly published 12-chunk synthetic LanceDB/BM25 index, injecting only the translation client and model workers. It reads the new JSONL line and checks every required field, UTC date grouping, raw backend scores/ranks, full candidate retention (12 dense, 12 lexical, 12 fused, 10 reranked versus 2 displayed), append counts, Unicode, errors, empty indexes, and `--no-trace`. Separate varied reranker scores verify score/ID/fused-rank provenance beyond top-N. Controlled-clock work verifies stage durations rather than record-construction overhead.
2. **Verified:** the CLI test loads a dummy DeepSeek credential from the environment, confirms it is available as a secret, and verifies it is absent from the trace. Settings and exception messages are never serialized; synthetic private exception text is also absent from traces and CLI errors.
3. **Verified:** `docs/data-layout.md` documents `data/traces/YYYY-MM-DD.jsonl` and the configured directory override.

Checks: `venv/Scripts/python.exe -m pytest tests/test_trace.py tests/retrieve tests/test_cli.py -q` passed (170 tests, 1 slow test deselected, including all 10 trace tests). The full default suite `venv/Scripts/python.exe -m pytest -q` passed once against the integrated T014/T016 source (889 tests, 3 slow tests deselected, exit 0); the local log is `.agent-local/t014-t016-default-pytest.log`. `git diff --check` passed. The required search-and-inspect check is exercised by the real CLI harness described above; no cloud requests, paid calls, private documents, or GPU/CPU model benchmarks were used.

Independent review identified a low-severity timing-boundary documentation error, independently confirmed against source: translation-server release occurs during `embedding_load`, not `embedding_unload`. The documentation now reflects that boundary and describes remaining-model release under `cleanup`; this documentation-only correction was independently verified, and the current complete review has no findings at identity `039b948057af545a`. No source or tests changed after the full-suite pass, and T014 remains in `review`.

Limitations: traces intentionally retain original and translated query text as local private data. A storage failure can prevent append and makes the CLI fail with a type-only diagnostic. Skipped stages are absent; stages that fail retain elapsed time and available earlier candidates. T013's open performance/no-spill measurements remain outside this task. No user acceptance is claimed.
