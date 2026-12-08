# Status

Updated: 2026-12-08

## Current Focus

M2 — Persistent incremental index has met its exit criteria and awaits acceptance ([ROADMAP.md](ROADMAP.md)). [T009](tasks/T009-ingest-command.md) is complete and in `review`; its activation and cleanup reviews have no remaining findings. Ingestion uses cached parsing and receipts, updates paired dense/lexical indexes, and activates the requested version only after successful completion. The prototype loader, chunker, embedders and store are removed; the Streamlit entrypoint displays its planned unavailable message until T019.

Final-source checks passed **804 tests, 2 deselected**; combined ingestion/store checks passed **24 cases**. The independent activation reviewer passed **35 targeted tests**, including receipt-save and activation-failure retry handling. The final installed CLI run took **4.601 s**, skipped all **21 documents**, and parsed/embedded/failed zero. Its active manifest matched the requested configuration; all **21 documents / 2,155 chunks** remained indexed and all **42 original and sidecar hashes** were unchanged. Prior real first-ingest and isolated synthetic add/sidecar/delete results remain in [T009 Result](tasks/T009-ingest-command.md#result).

[T007](tasks/T007-structure-aware-chunker.md) (`2d2e6ff`), [T008](tasks/T008-embedder-and-index-store.md) (`eb05947`) and T009 remain in `review`, awaiting acceptance. T001–T006, [T010](tasks/T010-gold-evaluation-set.md), and [T011](tasks/T011-query-translation.md) are already accepted and `done`; their task records own the acceptance and verification evidence. M1 exit criteria are met.

## Waiting on the User

T007, T008 and T009, and M2 as a whole, await the user's acceptance or explicit delegated acceptance authority. The authorized [technical clarifications](docs/decisions/0002-pipeline-architecture.md) define qualified chunk identity and index activation/failure policy; they do not constitute final task acceptance.

The reference-list extraction choice remains open: install Docker Desktop with WSL2 for GROBID, or retain the MinerU + LLM path. Until decided, use MinerU + LLM as recorded in ADR 0002.

## Obstacles

No implementation blocker remains for T009. A fresh requirements installation remains unverified: both ONNX distributions own 317 shared paths. Current DirectML and CPU providers passed verification; requirements and ADR 0001 retain provider checks and conditional repair guidance. The slow MinerU parser smoke was not rerun. Snapshot rebuild and retained-generation limits remain documented in T008 and T009.

## Next Step

Delegate [T012](tasks/T012-hybrid-retrieval-and-search.md) in M3. T009's `review` status and accepted T011 satisfy its dependencies under [TASK_FORMAT.md](docs/engineering/TASK_FORMAT.md); synchronize its task and roadmap status when assigning execution. The orchestrator coordinates independent review and resource-efficient execution while subagents perform implementation, editing, testing and fixes. The existing one-off continuation remains active for 2026-12-08 09:47:47 Europe/Bratislava (08:47:47 UTC).
