---
id: T013
title: Add the reranker and the model lifecycle
milestone: M3
status: partial
depends_on: [T012]
area:
  - "src/ragshelf/retrieve/rerank.py"
  - "src/ragshelf/models/**"
  - "src/ragshelf/retrieval/**"
  - "src/ragshelf/cli.py"
  - "tests/retrieve/test_rerank.py"
  - "docs/decisions/0002-pipeline-architecture.md"
  - "src/ragshelf/retrieve/hybrid.py"
  - "tests/retrieve/test_hybrid.py"
  - "tests/fakes.py"
  - "src/ragshelf/embed/__init__.py"
  - "tests/models/**"
---

# T013 — Add the reranker and the model lifecycle

## Goal

Rerank fused candidates with Qwen3-Reranker and manage which model occupies the GPU, including the local LLM server.

## Sources

- [Reranker row and measurements in ADR 0001](../docs/decisions/0001-model-stack.md)
- [Models in GPU memory in ADR 0002](../docs/decisions/0002-pipeline-architecture.md)

## Scope

In scope: Reranker over the top fused candidates, sigmoid scores, top-N to the caller. Lifecycle manager that ensures one model at a time, including starting and stopping `llama-server` for local mode. Measure the local query path (translate → embed → rerank → generate) with each swap strategy considered (restart server, CPU for embedder/reranker) and record the numbers and the chosen strategy in ADR 0002. Delete `retrieval/reranker.py`. A lexical fake reranker in `tests/fakes.py`.

Out of scope: Score thresholds for abstention (T017).

## Acceptance Criteria

1. Unit tests with the fake reranker check ordering and top-N.
2. A slow test ranks a relevant passage above two distractors.
3. Local-mode timings and peak VRAM per strategy are recorded in ADR 0002, and the chosen strategy keeps VRAM under 6 GiB without spilling to shared memory.
4. `retrieval/reranker.py` is deleted.

## Checks

- `venv/Scripts/python.exe -m pytest tests/retrieve/test_rerank.py` and `-m slow`
- Timing runs with `nvidia-smi` sampling, recorded in ADR 0002.

## Open Questions

None

## Result

Implemented Qwen3-Reranker with local-only bf16 CrossEncoder inference, sigmoid
scores, deterministic ordering/top-N, and an owned worker using T008's bounded
RPC transport. Search reranks only the configured fused depth and retains RRF
provenance separately from reranker scores. The legacy reranker was deleted;
repository search found no consumers. An owned local-server adapter refuses an
occupied port and participates in the sequential GPU ownership registry.

Orchestrator-approved bounded scope extensions: hybrid search and its tests for
lifecycle/reranking wiring; shared lexical fake required by this task; embedder
CPU ownership so CPU benchmark stages can run beside the owned local GPU server.
The orchestrator also approved Windows CPU ownership tests under `tests/models/`
for the creation-time Job Object boundary used by workers and the native server.
Parent-side release no longer initializes a CUDA context. No private library
text was used for model checks or timing fixtures. Model lifecycle and benchmark
helpers live under the task's existing `src/ragshelf/models/**` scope.

Verified criteria 1, 2 and 4: lexical fake ordering/top-N tests, real synthetic
three-passage relevance check, and legacy removal. The real Qwen and existing
Harrier unload checks both passed, including returning raw device usage within
100 MiB of baseline. After the atomic Windows job boundary and protocol-only
client regression fix, the full CPU suite passed: 852 passed / 3 deselected.
The final Harrier/Qwen slow run passed: 2 passed / 10 deselected. Seventeen new
Windows CPU checks cover creation-time membership, descendant/root-exit cleanup,
owner crash, unrelated-process preservation, creation failures, and retryable
cleanup ownership. `git diff --check` passed. Local logs:
`.agent-local/t013-full-boundary.log` and `.agent-local/t013-slow-boundary.log`.

Independent compute review found a benchmark-only acquisition cleanup gap
(`4c9812a292`): tokenizer or thread-start failures could leave the telemetry
sampler running. The fix prepares fallible fixtures before telemetry acquisition
and protects sampler/thread startup immediately, attempting every cleanup while
preserving the original error. Nine CPU fault regressions plus affected lifecycle
and retrieval checks passed: 62 passed / 1 slow deselected. The measured normal
pipeline, model settings and sampler cadence are unchanged; no GPU measurements
were rerun for this cleanup-only fix. Independent fix review completed with no findings at compute identity `7210251c7966f138`; process ownership review is current and has no findings at `9a2b29d4bbf131cd`. Both the earlier client compatibility finding `02a70f4ac3` and sampler finding `4c9812a292` are fixed and independently verified. The added `tests/models/test_benchmark.py` was explicitly reviewed at SHA-256 `0352eeb53e214bdffc2dd64476977974e618908256f9bfb7d09c52a860e2bec1` and its nine fault tests passed.

Criterion 3 remains partial. [ADR 0002](../docs/decisions/0002-pipeline-architecture.md#t013-local-strategy-measurements--2026-12-08)
records the reproducible synthetic fixture, method, timings, peak dedicated and
shared/non-local memory, sampler failures, and limitations. Sequential GPU
restart completed in 53.803 seconds with the atomic Windows job boundary, with a
largest valid total-memory sample of 5,406 MiB and per-process dedicated peaks
below 6 GiB. CPU bf16 reranking failed
at the 180-second deadline; generation was not reached. The measured candidate
strategy is sequential GPU swapping. Windows counters showed nonzero shared
allocations already at loaded-idle, with no LLM increase during inference; they
do not establish the absence of pressure-induced spill. The original under-6-GiB
and no-shared-spill criterion has not been relaxed. Strategy selection and these
checks do not constitute user acceptance; independent source and fix reviews are complete with no remaining findings. Criterion 3 remains open: closure requires reproducible evidence that a selected complete local strategy stays under 6 GiB without pressure-induced shared-memory spill. The 180-second CPU-path failure remains recorded as a measured alternative limitation, not a successful full-path timing. No criterion has been relaxed.
