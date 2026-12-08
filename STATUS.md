# Status

Updated: 2026-12-08

## Current Focus

Active milestone: M2 — Persistent incremental index ([ROADMAP.md](ROADMAP.md)). [T007](tasks/T007-structure-aware-chunker.md) implementation is complete and in `review`, awaiting acceptance. Tier-2 delegated execution delivered structure-aware chunking and `inspect --chunks`; independent review has no remaining findings after the short-section merge fix.

Final-source checks: **769 passed, 1 deselected** in the fast suite; **32 passed** in chunking tests; installed CLI inspection succeeded for **21/21 documents**. The library produced **2,155 chunks**, excluding **426 reference blocks**; the **66 chunks above the configured maximum** each contain one flagged whole table. Detailed coverage, distributions and identity limits are in [T007 Result](tasks/T007-structure-aware-chunker.md#result).

T001–T006, [T010](tasks/T010-gold-evaluation-set.md), and [T011](tasks/T011-query-translation.md) are already accepted and `done`; their task records own the acceptance and verification evidence. M1 exit criteria are met. This session has not newly accepted those results.

## Waiting on the User

T007 awaits the user's acceptance or explicit delegated acceptance authority. The [technical clarification](docs/decisions/0002-pipeline-architecture.md#t007-technical-clarification--2026-12-08) records the authorized technical decision: stable section/group IDs with a separate document-wide ordinal and qualified locality boundaries. That authorization does not constitute final task acceptance.

The reference-list extraction choice remains open: install Docker Desktop with WSL2 for GROBID, or retain the MinerU + LLM path. Until decided, use MinerU + LLM as recorded in [ADR 0002](docs/decisions/0002-pipeline-architecture.md).

## Obstacles

No implementation blocker remains for T007. T008 must budget heading prefixes and model-specific special tokens before embedding: the T007 text maximum does not guarantee embedded-input size.

## Next Step

Delegate [T008](tasks/T008-embedder-and-index-store.md), the next dependency-ready task. T007's `review` status satisfies its dependency under [TASK_FORMAT.md](docs/engineering/TASK_FORMAT.md), without waiting for acceptance; synchronize T008's task and roadmap status when assigning execution. The orchestrator coordinates independent review and resource-efficient execution while subagents perform implementation, editing, testing and fixes. T012 still depends on T009 and T011.
