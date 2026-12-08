# Status

Updated: 2026-12-08

## Current Focus

Active milestone: M3 — Retrieval with an evaluation baseline ([ROADMAP.md](ROADMAP.md)). [T014](tasks/T014-query-tracing.md) is complete and in `review`, awaiting acceptance. Searches now record local JSONL traces with stage candidates, scores and timings, plus `--no-trace`. Independent review and the timing-boundary documentation fix review have no remaining findings. [T016](tasks/T016-context-assembly.md) is committed as `42a41f2` and remains in `review` with no independent findings.

The shared T014/T016 default regression passed **889 tests, 3 deselected**, exit 0 in **42.84 s**. T014 targeted checks passed **170 tests, 1 deselected**; independent review passed **11 focused tests**, including controlled-clock timing and read-only index-hash checks. The real CLI dispatch over a synthetic 12-chunk index with injected model adapters verified trace output without paid calls or model benchmarks. Task records own detailed evidence and limits.

[T013](tasks/T013-reranker-and-model-lifecycle.md) is a usable `partial` result committed as `80f3350`; criterion 3 remains open because no-spill is unverified and the CPU full path timed out at 180 s. T014/T016 Scopes explicitly exclude consumption of that open performance criterion. M2 exit criteria are met pending acceptance. T007–T009 and T012 also remain in `review`; T001–T006, T010 and T011 are accepted and `done`. M1 exit criteria are met.

## Waiting on the User

T007–T009, T012, T014, T016 and M2 await acceptance. T013 remains partial with its listed open criterion; source-review completion does not grant acceptance or relax that criterion. The authorized [technical clarifications](docs/decisions/0002-pipeline-architecture.md) do not constitute final task acceptance.

The reference-list extraction choice remains open: install Docker Desktop with WSL2 for GROBID, or retain the MinerU + LLM path. Until decided, use MinerU + LLM as recorded in ADR 0002.

## Obstacles

T013 criterion 3 requires reproducible evidence of a complete selected strategy under 6 GiB without pressure-induced shared-memory spill. Current counters do not establish that guarantee. Fresh ONNX requirements installation and the slow MinerU smoke remain unverified as recorded in T009; snapshot rebuild, backend-cutoff membership and all-row metadata limits remain in their owning tasks.

## Next Step

Proceed to [T015](tasks/T015-retrieval-evaluation.md) using accepted T010 and T014's reviewed trace/retrieval result. [T017](tasks/T017-grounded-answers.md) can be assessed against T014/T016 outputs, but any abstention-threshold choice must be grounded in evaluation data and recorded before implementation relies on it. The orchestrator delegates implementation, editing, testing and fixes and coordinates review. The one-off continuation was consumed and deleted; no future automation remains active and no replacement is authorized.
