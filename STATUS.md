# Status

Updated: 2026-12-08

## Current Focus

Active milestone: M3 — Retrieval with an evaluation baseline ([ROADMAP.md](ROADMAP.md)). [T014](tasks/T014-query-tracing.md) is in progress with tier-2 Sol medium executor `/root/t014`; [T016](tasks/T016-context-assembly.md) context assembly in M4 is complete and in `review`, awaiting acceptance; independent review has no findings. Its pure assembler and configurable 4096-token budget passed 38 context/config tests, including 15 context cases and no-model-import checks. Both consume the usable [T013](tasks/T013-reranker-and-model-lifecycle.md) partial result committed as `80f3350`; neither consumes its open criterion 3 performance/no-spill guarantee. Their task Scopes record the dependency exemption; T014 retains ownership of its unfinished implementation.

Preserved full-suite checks: **852 passed, 3 deselected**; slow Harrier/Qwen checks: **2 passed, 10 deselected**, including raw release. The final sampler-cleanup fix passed **62 focused tests, 1 deselected**, and independent review passed **9 CPU fault tests**. Final sequential-GPU restart took **53.803 s**; total-memory sampling recorded **184 observations**, rejected **25 invalid values**, and found a largest valid **5,406 MiB** sample. The 21 Windows observations included an unchanged **104 MiB** shared allocation for the LLM; this does not prove absence of spill. Details and closure criteria are in [T013 Result](tasks/T013-reranker-and-model-lifecycle.md#result) and ADR 0002.

M2 exit criteria are met pending acceptance. [T007](tasks/T007-structure-aware-chunker.md) (`2d2e6ff`), [T008](tasks/T008-embedder-and-index-store.md) (`eb05947`), [T009](tasks/T009-ingest-command.md) (`7eba2a9`) and [T012](tasks/T012-hybrid-retrieval-and-search.md) (`7713d9f`) remain in `review`. T001–T006, [T010](tasks/T010-gold-evaluation-set.md), and [T011](tasks/T011-query-translation.md) are accepted and `done`; their task records own the evidence. M1 exit criteria are met.

## Waiting on the User

T007–T009, T012, T016 and M2 await acceptance. T013 remains partial with its listed open criterion; source-review completion does not grant acceptance or relax that criterion. The authorized [technical clarifications](docs/decisions/0002-pipeline-architecture.md) do not constitute final task acceptance.

The reference-list extraction choice remains open: install Docker Desktop with WSL2 for GROBID, or retain the MinerU + LLM path. Until decided, use MinerU + LLM as recorded in ADR 0002.

## Obstacles

T013 criterion 3 requires reproducible evidence of a complete selected strategy under 6 GiB without pressure-induced shared-memory spill. Current counters do not establish that guarantee. Fresh ONNX requirements installation and the slow MinerU smoke remain unverified as recorded in T009; snapshot rebuild, backend-cutoff membership and all-row metadata limits remain in their owning tasks.

## Next Step

Complete T014 tracing and its required checks, obtain independent review, resolve supported findings and integrate its coherent result. Preserve its unfinished tracing/retrieval/CLI/documentation changes during T016 integration. T016's tokenizer injection and generation-prompt integration remain T017 concerns; T017 also needs T014. Dependency exemptions exclude T013's open performance criterion under [TASK_FORMAT.md](docs/engineering/TASK_FORMAT.md). The orchestrator delegates implementation, editing, testing and fixes and coordinates review. The one-off continuation was consumed and deleted after firing; no future automation remains active and no replacement is authorized.
