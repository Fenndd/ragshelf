# Status

Updated: 2026-12-08

## Current Focus

Active milestone: M3 — Retrieval with an evaluation baseline ([ROADMAP.md](ROADMAP.md)). [T015](tasks/T015-retrieval-evaluation.md) is in progress with tier-2 Sol medium executor `/root/t015`, which owns its task file and assigned implementation paths. The baseline covers all **69 gold intents in ru/sk/en** using local models only; no paid-cloud evaluation is authorized. The batched 207-query GPU baseline is running; its stable implementation review has no findings at identity `8c6b1592cd078f19`, while the baseline artifact remains pending. Label the route and limits in the report.

[T017](tasks/T017-grounded-answers.md) has a finished, independently reviewed phase 1 core; the whole task remains `partial`. Its final core review has no findings at `a9dc916f0595e35f`; 40 core tests passed, including the strengthened nested-JSON regression, with 238 combined tests passed before that focused repair. CLI, trace and legacy integration are phase 2, queued after T015 is committed; the original goal and acceptance criteria remain unchanged. The threshold is an explicit parameter pending T015 score data; Phase 1 used no GPU, cloud calls or real-model checks; route tokenizers, calibration and real cloud/local criteria remain unverified.

[T014](tasks/T014-query-tracing.md) is committed as `06b2259`; [T016](tasks/T016-context-assembly.md) is committed as `42a41f2`. Both remain in `review` with no independent findings. Their shared regression passed **889 tests, 3 deselected**. Accepted T010 and reviewed T014 satisfy T015's prerequisites.

[T013](tasks/T013-reranker-and-model-lifecycle.md) is a usable `partial` result committed as `80f3350`; criterion 3 remains open because no-spill is unverified and the CPU full path timed out at 180 s. T014/T016 Scopes explicitly exclude consumption of that open performance criterion. M2 exit criteria are met pending acceptance. T007–T009 and T012 also remain in `review`; T001–T006, T010 and T011 are accepted and `done`. M1 exit criteria are met.

## Waiting on the User

T007–T009, T012, T014, T016 and M2 await acceptance. T013 remains partial with its listed open criterion; source-review completion does not grant acceptance or relax that criterion. The authorized [technical clarifications](docs/decisions/0002-pipeline-architecture.md) do not constitute final task acceptance.

The reference-list extraction choice remains open: install Docker Desktop with WSL2 for GROBID, or retain the MinerU + LLM path. Until decided, use MinerU + LLM as recorded in ADR 0002.

## Obstacles

T013 criterion 3 requires reproducible evidence of a complete selected strategy under 6 GiB without pressure-induced shared-memory spill. Current counters do not establish that guarantee. Fresh ONNX requirements installation and the slow MinerU smoke remain unverified as recorded in T009; snapshot rebuild, backend-cutoff membership and all-row metadata limits remain in their owning tasks.

## Next Step

Complete T015's baseline artifact, independently verify its results, and commit its coherent result before T017 phase 2 builds on the committed core. Use the gold-score data to record the threshold decision; begin T017 phase 2 CLI/trace/legacy integration only after T015 is committed. Preserve each worker's unfinished changes. T013's functional path is available; its open memory criterion is not being retested by this task. The orchestrator delegates implementation, editing, testing and fixes and coordinates review. The one-off continuation was consumed and deleted; no future automation remains active and no replacement is authorized.
