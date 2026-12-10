# Retrieval evaluation

Run the complete validated gold set against the current index, without ingestion:

```powershell
$env:RAGSHELF_LLM__ROUTE = 'local'
venv/Scripts/ragshelf.exe eval retrieval
venv/Scripts/ragshelf.exe eval retrieval --output data/eval/retrieval-next.json --baseline data/eval/retrieval-baseline-local.json
```

The command requires the explicitly configured local route. It rejects a cloud route before loading models or making requests. This baseline does not evaluate the default cloud translator. `--gold` overrides the default `<paths.eval>/gold.jsonl`; validation still enforces the full gold format, library references, physical page bounds and set-level rules. The default output is `<paths.eval>/retrieval-metrics.json`. The command prints only phase progress, aggregate query count and configuration/index hashes; failures print the exception type and return a nonzero exit status.

## Relevance and metrics

Gold labels are defined in [gold-set-format.md](gold-set-format.md). One relevant item for scoring is an **indexed chunk**. An item is relevant if its exact library-relative `doc_id` matches an evidence document and its inclusive, 1-based physical `page_span` intersects any labelled page of that document. A missing page span is not a match. Evidence `section` is a review aid and does not affect scoring. An answerable intent without any matching indexed chunks fails preflight before model loading. Relevance is mapped against the complete pinned index, rather than only the retrieved candidates.

- Recall@k is the number of distinct relevant chunks in the first k ranked chunks divided by **all relevant chunks in that index**, including unretrieved chunks. k is 5, 10 and 50.
- MRR is the reciprocal rank of the first relevant chunk in the complete available stage ranking, or zero when none is retrieved. The report averages those reciprocal ranks.
- nDCG@10 uses binary relevance, gain 1 for a relevant chunk, and discount `1/log2(rank+1)`. Its ideal ranking contains `min(10, number of relevant indexed chunks)` relevant chunks. This denominator includes relevant chunks absent from retrieval.
- Repeated chunk IDs are removed, preserving first occurrence, before assigning rank positions. Different overlapping chunks remain distinct relevant items.
- Empty retrieval rankings score zero for answerable intents. Unanswerable intents have no relevant items; relevance metrics are undefined (`null` in per-query records), and those intents are excluded from all relevance means. They are still translated, retrieved and reranked, and their counts and top reranker scores are retained.

Results are macro means over answerable intents independently for ru, sk and en, each with the same intent population. The reported language is the gold query variant, even if the translator reports another language. Each stage reports its contributing query count. Dense and BM25 use their full configured candidate rankings; fused uses the complete reciprocal-rank-fusion union. Recall@50 on the fused stage measures the default pre-reranking cutoff. The reranked stage uses the **complete scored rerank-depth ranking**, before `context_top_n` truncation, so recall@10 does not accidentally measure the default eight context chunks. Its recall@50 is also provided for a consistent report schema. MRR is limited to the available stage ranking (normally 100 dense/BM25, up to 200 fused, and 50 reranked).

These are standard binary chunk metrics using page-derived relevance, a coarse proxy: a chunk can overlap a labelled page while containing text unrelated to the answer. They do not measure evidence-page coverage, answer completeness or citation quality. Chunking changes the relevance universe and therefore the recall and ideal-DCG denominators; cross-chunker comparisons must take that limitation into account. No answerability score threshold is selected here.

## Execution and artifacts

The evaluator pins a read-only index generation and reads all chunk metadata once. It uses the actual query translation prompt and parser for **every** language variant, without substituting the gold English query for Russian or Slovak translations. It amortizes model loads by phase: one owned local translator, then one query embedder encoding all actual English results, then one reranker scoring each query's configured candidates. Every phase unloads its owned model before the next loads, and `finally` also cleans up on failure. Retrieval and reranking reuse the production helpers. A failure aborts the full run; no query is silently dropped from a successful metric denominator.

Normal local search traces preserve the original and actual translated queries, full dense/BM25/fused/reranked candidate IDs, scores, ranks and final context result IDs. They remain under ignored `data/traces/` and must not be copied to assistants or committed. Their `total` duration includes the batched run while a query is pending; `query_embedding` measures cached vector delivery in this evaluator. These trace latencies are not independent end-to-end search performance measurements.

The ignored metrics JSON contains configuration hash, index ID and generation, gold-file SHA-256, retrieval parameters, counts, metric semantics, aggregate metrics, and content-free per-query records: intent ID, gold language, answerability label, relevant-chunk count, metrics and top reranker score. The latter preserves calibration inputs for T017; it does not select a threshold. No query strings, document names, passages, reference answers or document metadata enter this artifact. Only aggregates and identifiers/hashes belong in the tracked baseline.

`--baseline` reads a saved metrics JSON and adds per-language/stage deltas (new minus baseline), plus the baseline configuration hash and index ID. It rejects different schema versions, gold-file hashes, metric semantics or population counts. Configuration and index IDs may differ so deliberate setup comparisons remain possible; the compared hashes are retained. The command never overwrites the baseline unless the caller explicitly gives that same path as `--output`.
