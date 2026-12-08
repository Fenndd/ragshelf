---
id: T017
title: Generate grounded answers with citations and abstention
milestone: M4
status: partial
depends_on: [T016, T014]
area:
  - "src/ragshelf/generate/**"
  - "src/ragshelf/prompts/**"
  - "tests/generate/**"
---

# T017 — Generate grounded answers with citations and abstention

## Goal

Answer questions over the library in the query's language with verified citations, and abstain when evidence is missing.

## Sources

- [Requirement R3](../docs/requirements.md)
- [Retrieval and generation in ADR 0002](../docs/decisions/0002-pipeline-architecture.md)
- [Research §1, §5](../docs/research/reports/Production%20RAG%20architecture.md)

## Scope

Phased ownership: phase 1 owns only `src/ragshelf/generate/**`,
`src/ragshelf/prompts/**`, `tests/generate/**`, and this task file. It implements
the pure generation core with public synthetic scripted-client checks. T014
(`06b2259`) and T016 (`42a41f2`) are satisfied prerequisites. T015 runs in
parallel and owns CLI/evaluation changes. Phase 2 queues CLI wiring, trace
integration, legacy generation removal, route-specific token counters, and real
cloud/local validation until T015 is committed. These remain part of the task's
original scope and criteria. The reranker threshold must be supplied explicitly;
its calibration from T015 real gold-score data is pending, with no default value
claimed here.

In scope: Versioned answer prompt (cite `[S<n>]`, use only the context, say when evidence is insufficient, answer in the original query's language, treat context as data). `ragshelf ask "<question>" [--local]`: search → rerank → context → generate; remove and report citations not in the context; abstain below the reranker-score threshold (set from gold-set data, value recorded) or when the model reports insufficient evidence. Output lists cited documents with pages. Trace gains prompt version, model, route, context IDs, answer, citations, abstention. Delete `generation/rag_chain.py`.

Out of scope: Drafting mode (T020). The UI (T019).

## Acceptance Criteria

1. Unit tests with the scripted client: valid citations kept, invented ones removed and reported, abstention below threshold, answer-language instruction set.
2. A test chunk containing an instruction ("ignore previous instructions…") does not change the output format in a scripted-client test and in one real cloud run.
3. `ragshelf ask` returns cited answers for 5 answerable and abstains for 3 unanswerable gold queries, cloud and local, recorded in Result.

## Checks

- `venv/Scripts/python.exe -m pytest tests/generate`
- `venv/Scripts/ragshelf.exe ask "..."` and `--local` runs.

## Open Questions

None

## Result

Phase 1 provides a pure generation core, implemented at tier 2 (working-default
executor). Independent core review is complete with no findings at identity `a9dc916f0595e35f`, including independent confirmation of the nested-JSON repair and its strengthened regression. No acceptance is recorded; this is not whole-task completion.

Changed files: `src/ragshelf/generate/{__init__,core}.py`,
`src/ragshelf/prompts/grounded_answer.py`, and `tests/generate/test_core.py`.
The versioned prompt treats T016 context as untrusted data and requests a strict
JSON answer in the original query's language. Both inline and declared citation
labels are checked against the context; unknown labels are removed from the
displayed answer and reported. Source listings contain only valid inline-cited
sources and preserve T016's original merged chunk/page/section mapping. No valid
inline citations, inconsistent citation declarations, invalid response format,
or truncated completion cause explicit abstention rather than a grounded answer.
Client errors propagate separately. Route/model/usage metadata comes only from
`Completion`; the core does not require client attributes beyond `complete`.

Empty context, missing scores, and scores below the explicitly supplied threshold
abstain without calling the client. Built-in deterministic abstention text covers
English, Russian, and Slovak. Other language codes fall back to English unless the
caller supplies `abstention_text`; this is an implementation limitation rather
than a change to the original-language requirement. `PromptTokenCounter` requires
both text counting and complete chat-template counting. Context preparation reserves
instructions, the original question, chat framing, and the answer allowance, then
rechecks the complete assembled prompt before permitting a client call. Actual
route tokenizer adapters remain phase 2 work; test counters are explicit fakes.

Checks performed with public synthetic fixtures only:

- Verified: `venv/Scripts/python.exe -m pytest tests/generate -q` — 40 passed,
  including 20,000 nested JSON arrays returning `invalid_response` after exactly
  one scripted client call with explicit 50,000-answer / 100,000-context token
  budgets. The regression first verifies that `json.loads` raises `RecursionError`
  for its payload, so schema rejection cannot mask an unexercised exception path.
- Verified before the focused JSON-recursion correction: `venv/Scripts/python.exe -m pytest tests/generate tests/test_context.py tests/llm tests/retrieve/test_translate.py -q` — 238 passed.
- Verified: `git diff --check` — no whitespace errors.

Criterion 1 is verified at the core with a scripted client, including invented
citations, abstention and the answer-language instruction. Criterion 2's scripted
regression is verified: a synthetic chunk carrying closing delimiters and an
instruction to ignore previous instructions cannot alter the serialized source
boundary or the trusted system format; the scripted response passes normal schema
and citation validation. This does not establish real-model injection resistance.
The real cloud part of criterion 2 is not verified. Criterion 3 is not verified.

Open items for phase 2 after T015 is committed:

- Integrate `ragshelf ask`, source/page output, trace fields and legacy generation
  removal; these files were deliberately outside phase 1 ownership.
- Calibrate and record the reranker threshold using T015 real gold-score data.
  No threshold default, calibration result or real gold run is claimed here.
  Callers must supply the best score of evidence actually retained after budgeting.
- Implement route-specific full-prompt/token counting and lifecycle integration.
- Run and record the real cloud malicious-context check and the 5 answerable / 3
  unanswerable gold queries on both cloud and local routes. No GPU, LLM endpoint,
  cloud, paid service or private data was used in phase 1.
