# Status

Updated: 2026-12-08

## Current Focus

Active milestone: M3 — Retrieval with an evaluation baseline ([ROADMAP.md](ROADMAP.md)). [T012](tasks/T012-hybrid-retrieval-and-search.md) implementation is complete and in `review`, awaiting acceptance. It translates queries, retrieves dense and BM25 candidates from one read-only index snapshot, fuses ranks with RRF, and prints document/page fields and per-stage ranks. Independent review covered all eight assigned source/test paths and found no remaining issues.

Final-source checks passed **818 tests, 2 deselected**; targeted checks passed **158 tests**. Installed CLI searches in Russian, Slovak and English each returned **175 results** with document, page and rank fields. All **214 index file hashes** remained unchanged; the owned CPU translation servers were stopped after verification. Real-model checks establish execution and citation-field presence; labelled retrieval quality remains later evaluation work. Details are in [T012 Result](tasks/T012-hybrid-retrieval-and-search.md#result).

M2 exit criteria are met pending acceptance. [T007](tasks/T007-structure-aware-chunker.md) (`2d2e6ff`), [T008](tasks/T008-embedder-and-index-store.md) (`eb05947`) and [T009](tasks/T009-ingest-command.md) (`7eba2a9`) remain in `review`. T001–T006, [T010](tasks/T010-gold-evaluation-set.md), and [T011](tasks/T011-query-translation.md) are already accepted and `done`; their task records own the evidence. M1 exit criteria are met.

## Waiting on the User

T007–T009, T012 and M2 as a whole await the user's acceptance or explicit delegated acceptance authority. The authorized [technical clarifications](docs/decisions/0002-pipeline-architecture.md) define qualified chunk identity and index activation/failure policy; they do not constitute final task acceptance.

The reference-list extraction choice remains open: install Docker Desktop with WSL2 for GROBID, or retain the MinerU + LLM path. Until decided, use MinerU + LLM as recorded in ADR 0002.

## Obstacles

No implementation blocker remains for T012. Equal-score membership across backend top-k cutoffs follows each backend; metadata currently loads all index rows. Local translation-server lifecycle remains externally managed until T013. Fresh ONNX requirements installation and the slow MinerU smoke remain unverified as recorded in T009; snapshot rebuild and retained-generation limits remain documented in T008 and T009.

## Next Step

Delegate [T013](tasks/T013-reranker-and-model-lifecycle.md), whose T012 prerequisite is satisfied by `review` under [TASK_FORMAT.md](docs/engineering/TASK_FORMAT.md); synchronize its task and roadmap status when assigning execution. The orchestrator coordinates independent review and resource-efficient execution while subagents perform implementation, editing, testing and fixes. The existing one-off continuation remains active for 2026-12-08 09:47:47 Europe/Bratislava (08:47:47 UTC).
