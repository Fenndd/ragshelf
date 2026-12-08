---
id: T007
title: Implement the structure-aware chunker
milestone: M2
status: review
depends_on: [T006]
area:
  - "src/ragshelf/chunking/**"
  - "tests/chunking/**"
  - "src/ragshelf/cli.py"
  - "docs/decisions/0002-pipeline-architecture.md"
  - "tasks/T007-structure-aware-chunker.md"
---

# T007 — Implement the structure-aware chunker

## Goal

Split documents into heading-aware chunks with deterministic IDs, heading paths, and page spans, sized with the embedder's tokenizer.

## Sources

- [Chunking in ADR 0002](../docs/decisions/0002-pipeline-architecture.md)
- [Research §3](../docs/research/reports/Production%20RAG%20architecture.md)

## Scope

In scope: Chunker per ADR 0002 with parameters from configuration and a version constant; token counts from the harrier tokenizer (tokenizer only, no model load). Each chunk carries ID, text, embedded text (heading path + text), heading path, page span, block types. `ragshelf inspect <doc_id> --chunks` prints chunk count and token-size distribution.

Out of scope: Embedding and storage (T008). LLM-written prefixes and parent/child retrieval (after M3).

## Acceptance Criteria

1. Body text is fully covered: joining chunk texts (minus overlap) reproduces the document body; references are excluded.
2. No chunk exceeds the maximum except a single table, equation, or code block, which is flagged.
3. The same document yields identical chunk IDs on repeated runs. Editing body text in one section or merged group changes only that group's chunk IDs when heading ancestry, duplicate-heading occurrences, and merge-group membership stay unchanged. Document-wide reading order is stored separately. See the [2026-12-08 technical clarification](../docs/decisions/0002-pipeline-architecture.md#t007-technical-clarification--2026-12-08) for identity boundaries and delegated technical decision authority.
4. Golden tests on fixtures pass; the size distribution over `data/library/` is recorded in Result.

## Checks

- `venv/Scripts/python.exe -m pytest tests/chunking`
- `venv/Scripts/ragshelf.exe inspect <doc_id> --chunks` over the library.

## Open Questions

None

## Result

Implementation is complete and awaits acceptance. Delegated Tier 2 execution
implemented `src/ragshelf/chunking/`, `tests/chunking/`, and the CLI's `--chunks`
dispatch. The dated ADR clarification records the orchestrator's technical
decision resolving the original global-ordinal/section-stability conflict; this
task's criterion 3 now states the qualified identity guarantee. The executor did
not commit or edit shared status/roadmap files; integration is orchestrator-owned.

| Criterion | Outcome and evidence |
| --- | --- |
| 1 — body coverage and reference exclusion | **Verified.** Synthetic golden and recursive/Unicode/overlap tests pass. A local run over all 21 library documents reconstructed every normalized body exactly after removing recorded overlap prefixes: 7,010 body blocks, 426 separately stored reference blocks excluded, zero coverage failures. This verifies the normalized `Document` contract, not the upstream correctness of reference classification in the original files. |
| 2 — maximum and atomic blocks | **Verified.** Tests cover tables, equations, code, captions and hard Unicode fallback. Library run: zero oversize-contract failures; the 66 chunks above 800 tokens each contain exactly one whole table and are flagged. Overlap occurs in 245 chunks with zero overlap-budget failures. |
| 3 — deterministic qualified locality | **Verified.** Tests cover unchanged runs, section growth preserving later IDs despite shifted global ordinals, repeated sibling headings, heading ancestry, and merged membership boundaries. Library run: zero repeated-run differences and zero duplicate IDs. |
| 4 — golden tests and library distribution | **Verified.** `venv/Scripts/python.exe -m pytest tests/chunking -q`: **32 passed**. Final-source installed `ragshelf.exe inspect <doc_id> --chunks` subprocesses: **21/21 exited 0**. Aggregate statistics are recorded below. |

Final-source checks also include the full fast suite: **769 passed, 1 deselected**;
`git diff --check` passed. Independent review identified a short-section merge
guard that incorrectly applied the maximum to whole groups; the confirmed fix
groups short sections before splitting, and its regression produces 453- and
357-token chunks rather than leaving a 25-token section alone. The orchestrator
reported no remaining findings in the independent fix review.

Content-free measurements on the current local library (21 documents, defaults:
target 512, max 800, overlap 0.10, minimum section 100): **2,155 chunks**; text token
minimum **3**, median **395**, p90 **504**, p95 **563**, maximum **3,502**. Counts by
text-token interval:

| Tokens | Chunks |
| --- | ---: |
| 0–99 | 81 |
| 100–299 | 531 |
| 300–512 | 1,419 |
| 513–800 | 58 |
| 801+ | 66 |

Limits and identity boundaries:

- Sizes use the local harrier tokenizer without special tokens; no embedding
  model or cloud service is loaded. Library contents and metadata remain local;
  only content-free counters and token sizes were returned. Local measurement
  details are in ignored `.agent-local/t007-measurements.json` and the resumable
  checkpoint in `.agent-local/checkpoints/2026-12-08-t007/t007.md`.
- The maximum applies to chunk `text`. Heading-prefixed `embedded_text` has its
  own measured count: 70 chunks exceed the text maximum after adding the prefix;
  its maximum is 3,530. T008 must budget the prefix and model-specific special
  tokens when embedding; these measurements are not an embedding-size guarantee.
- Tables, equations, code and captions remain whole. An oversized caption fails
  explicitly because T007 permits oversize exceptions only for tables, equations
  and code. No library caption triggered that error. A configuration too small
  to hold even one Unicode character also fails explicitly rather than corrupting
  or dropping body text.
- Heading renames affect descendants; inserting an equal sibling can renumber
  later equal siblings. Crossing the short-section threshold can change merged
  group identity and its members' IDs. A merged group's display path is its first
  member's path; every heading is retained in the body. These boundaries are
  recorded in the ADR clarification, not an unconditional section-locality claim.

Acceptance: pending the user's acceptance or the project's explicit delegated
acceptance authority. `review` records implementation and verification completion.
