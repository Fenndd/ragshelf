# Status

Updated: 2026-12-08

## Current Focus

Active milestone: M3 — Retrieval with an evaluation baseline ([ROADMAP.md](ROADMAP.md)). [T015](tasks/T015-retrieval-evaluation.md) is complete and in `review`, awaiting acceptance. The local-only baseline completed all **207 queries / 69 intents in ru/sk/en** through translation, dense/BM25 retrieval, fusion and reranking. All four stages are reported per language; the 58 answerable and 11 unanswerable intents retain their declared populations. No paid-cloud baseline was authorized or run.

Checks passed **52 targeted tests** and **898 fast tests, 3 deselected**. Independent source review has no findings at `8c6b1592cd078f19`; additional baseline review recomputed all **60 metric cells** and verified artifact hashes, schemas, complete paired populations and current config/index identity. The baseline uses page-derived chunk relevance and evaluates full rerank rankings before context truncation; limitations and numbers are in [baseline.md](docs/evaluation/baseline.md).

[T017](tasks/T017-grounded-answers.md) phase 1 is committed as `de1ef38` and independently reviewed; the whole task remains `partial`. Phase 2 CLI/trace/legacy integration, route tokenizers, score calibration and real local/cloud checks remain pending. [T013](tasks/T013-reranker-and-model-lifecycle.md) remains `partial` at `80f3350` with no-spill unverified and a CPU full-path timeout. T007–T009, T012, T014 (`06b2259`) and T016 (`42a41f2`) remain in `review`; T001–T006, T010 and T011 are accepted and `done`. M1 exit criteria are met; M2 awaits acceptance.

## Waiting on the User

T007–T009, T012, T014–T016 and M2 await acceptance. T013 and T017 retain their listed open criteria. Paid-cloud permission for T017 real checks is pending; prior cloud authorization for other tasks does not authorize these checks. Technical decisions and independent reviews do not grant task acceptance.

The reference-list extraction choice remains open: install Docker Desktop with WSL2 for GROBID, or retain the MinerU + LLM path. Until decided, use MinerU + LLM as recorded in [ADR 0002](docs/decisions/0002-pipeline-architecture.md).

## Obstacles

T013 criterion 3 still requires evidence of a complete selected strategy under 6 GiB without pressure-induced shared-memory spill. T015's functional baseline does not close it. Fresh ONNX requirements installation and the slow MinerU smoke remain unverified; snapshot rebuild, backend-cutoff membership and all-row metadata limits remain in their owning tasks.

## Next Step

Continue the already planned T017 phase 2 with existing worker `/root/t017_core` after T015's commit: CLI, trace, legacy removal, route tokenizers, calibrated threshold and real local checks. Record score-data calibration before relying on a threshold; real cloud checks await authorization. Preserve completed review evidence and delegate all substantive work. The one-off continuation was consumed/deleted; no future automation or replacement is authorized.
