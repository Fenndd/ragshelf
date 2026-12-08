# Status

Updated: 2026-12-08

## Current Focus

Active milestone: M2 — Persistent incremental index ([ROADMAP.md](ROADMAP.md)). [T008](tasks/T008-embedder-and-index-store.md) implementation is complete and in `review`, awaiting acceptance. It provides the local harrier embedder, an owned model worker and versioned paired LanceDB/BM25 generations. Independent embed and index reviews have no remaining findings after the confirmed lexical-token and RPC-timeout issues were fixed.

Final-source checks: **793 passed, 2 deselected** in the fast suite; targeted checks **24 passed, 1 deselected**; slow checks **1 passed, 12 deselected**. Real English and Russian queries ranked the expected fixture first through LanceDB. Raw GPU memory measured **1,147 → 2,433 → 1,160 MiB** before load, after load and after unload, a **+13 MiB** difference. `lancedb==0.42.1` installed and imported on Python 3.14.10. Details and limits are in [T008 Result](tasks/T008-embedder-and-index-store.md#result).

[T007](tasks/T007-structure-aware-chunker.md) is committed as `2d2e6ff` and remains in `review`, awaiting acceptance. Its independent fix review has no remaining findings. T001–T006, [T010](tasks/T010-gold-evaluation-set.md), and [T011](tasks/T011-query-translation.md) are already accepted and `done`; their task records own the acceptance and verification evidence. M1 exit criteria are met.

## Waiting on the User

T007 and T008 await the user's acceptance or explicit delegated acceptance authority. The [T007 technical clarification](docs/decisions/0002-pipeline-architecture.md#t007-technical-clarification--2026-12-08) records the authorized technical decision; that authorization does not constitute final task acceptance.

The reference-list extraction choice remains open: install Docker Desktop with WSL2 for GROBID, or retain the MinerU + LLM path. Until decided, use MinerU + LLM as recorded in [ADR 0002](docs/decisions/0002-pipeline-architecture.md).

## Obstacles

No implementation blocker remains for T008. Writes rebuild complete paired snapshots; old generations remain for later compaction, and an abnormal writer exit can leave a lock requiring operator inspection. The model ownership registry covers cooperating adapters in this process. Production library indexing remains T009's scope.

## Next Step

Delegate [T009](tasks/T009-ingest-command.md), the next dependency-ready task. T008's `review` status satisfies its dependency under [TASK_FORMAT.md](docs/engineering/TASK_FORMAT.md), without waiting for acceptance; synchronize T009's task and roadmap status when assigning execution. The orchestrator coordinates independent review and resource-efficient execution while subagents perform implementation, editing, testing and fixes. T012 still depends on T009 and T011.
