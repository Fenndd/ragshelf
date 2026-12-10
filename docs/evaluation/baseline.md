# Retrieval baseline

This is the first full **local-route** retrieval baseline, recorded on 2026-12-08. The default cloud translation route was not evaluated; no paid cloud service was used. No retrieval parameters or answerability threshold were tuned.

## Dataset and identity

- Gold intents: 69; answerable: 58; unanswerable: 11.
- Query variants: 207 (69 each in ru, sk and en). Every query completed all four stages.
- Relevance means: 58 answerable queries per language/stage; unanswerable variants are retrieved but excluded from those means.
- Pinned index: 21 documents, 2155 chunks. The current index ID and generation still matched the pinned values after the run.
- Configuration SHA-256: `35478e17316516f115ed7a49c722d4921c156b9edb7b1c8ce5e1e68de6d01cab`.
- Index ID: `303220e64d995819df41354c5fa64d8ac916321f1b56b39985f66d52c3b2b680`.
- Index generation: `d367d7440e2f490a89964f175029a8d9`.
- Gold-file SHA-256: `ec0c3c84ba80084398a04a7ad42359d43e96e0468a6cb1fabb295a8dc24a1aad`.

The local translator was `bartowski/Qwen_Qwen3.5-9B-GGUF` (model asset `Qwen_Qwen3.5-9B-IQ4_XS.gguf`); retrieval used `microsoft/harrier-oss-v1-0.6b` (`web_search_query`) and `Qwen/Qwen3-Reranker-0.6B`. Dense and BM25 each returned up to 100 candidates, RRF used k=60, rerank depth was 50, and the final context limit was 8. Russian and Slovak variants used their actual model translations, without substituting the gold English variant.

## Metric definition

The ground-truth unit is a distinct indexed chunk whose exact document ID and inclusive 1-based physical page span overlap any gold-labelled page. Recall divides retrieved relevant chunks by **all** relevant chunks in the pinned index, including unretrieved chunks. Duplicate chunk IDs are removed before ranking. MRR uses the first relevant chunk in the complete available stage ranking; binary nDCG@10 uses an ideal list of `min(10, total relevant indexed chunks)`. Empty answerable rankings score zero; an answerable intent with no mapped chunks fails preflight. Unanswerable intents have undefined relevance metrics and are counted separately.

Relevant-chunk denominators across the 58 answerable intents: minimum 2, median 6, maximum 25. Each intent has the same denominator in every language and stage.

Page-derived relevance is a coarse proxy: a chunk can overlap a labelled page while containing unrelated text. These are binary chunk retrieval metrics, not evidence-page coverage or hit rate. Changing chunking changes the relevance universe and metric denominators. See [the full evaluator contract](retrieval.md) and [the gold format](gold-set-format.md).

## Results

All values are macro means in [0, 1], rounded to six decimal places. Recall@50 for the fused stage is the pre-reranking metric. Reranked metrics use all 50 scored candidates before the eight-item context cutoff; reranked recall@50 equals fused recall@50 because reranking only reorders that candidate set.

| Language | Stage | Recall@50 | Recall@5 | Recall@10 | MRR | nDCG@10 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| ru | dense | 0.815588 | 0.329964 | 0.461884 | 0.756076 | 0.484829 |
| ru | bm25 | 0.630249 | 0.228829 | 0.333893 | 0.600704 | 0.334595 |
| ru | fused | 0.776622 | 0.312175 | 0.426035 | 0.727447 | 0.436155 |
| ru | reranked | 0.776622 | 0.331716 | 0.437393 | 0.795150 | 0.476573 |
| sk | dense | 0.799423 | 0.344093 | 0.455563 | 0.797627 | 0.491492 |
| sk | bm25 | 0.635312 | 0.222002 | 0.345994 | 0.616908 | 0.349330 |
| sk | fused | 0.770118 | 0.298835 | 0.415778 | 0.760577 | 0.435428 |
| sk | reranked | 0.770118 | 0.313627 | 0.443964 | 0.782635 | 0.473286 |
| en | dense | 0.817402 | 0.334480 | 0.451935 | 0.779690 | 0.485060 |
| en | bm25 | 0.662221 | 0.243197 | 0.342868 | 0.605536 | 0.347068 |
| en | fused | 0.774206 | 0.321840 | 0.434219 | 0.760265 | 0.449092 |
| en | reranked | 0.774206 | 0.314461 | 0.428091 | 0.785632 | 0.464903 |

Dense recall@50 exceeds fused recall@50 in all three languages. Reranking improves MRR and nDCG@10 over the fused ordering in each language, while its recall@10 remains below dense recall@10. These are observations of this fixed local-route setup; parameter tuning is a follow-up task.

## Artifacts and validation

Full-precision aggregate/per-query metrics are saved locally in ignored `data/eval/retrieval-baseline-local.json`. The content-free `data/eval/retrieval-calibration-local.json` preserves all 207 top reranker scores with intent ID, language and gold answerability label, plus run hashes, for T017. No threshold was selected in T015. Actual queries/translations and full candidate traces remain in ignored `data/traces/`; neither those strings nor document names/metadata are included here or in the metric/calibration JSON.

The evaluator batches model phases and explicitly unloads the translator, embedder and reranker between phases and in final cleanup. All 207 saved trace records report success, and their full rerank candidate counts are 50. Post-run process inspection found zero llama-server processes and zero embedding/reranker worker processes. The maximum trace-covered batched runtime was 918.6 seconds; this includes time a query waits for other queries and is not independent per-query search latency.

Verified checks: hand-computed metrics and fake pipeline/CLI tests (`52 passed` for `tests/eval tests/test_cli.py`); the full default fast suite (`898 passed, 3 deselected`); and the full local CLI run (`207/207` completed). A post-run aggregate check confirmed the query population, metric bounds, full stage traces, fused/reranked recall@50 equality and unchanged index ID/generation. The three deselected tests load real models; the full baseline itself exercised the real translation, embedding and reranking models.

Use `--baseline data/eval/retrieval-baseline-local.json` with a later run to save per-language/stage deltas. Comparison rejects incompatible gold-file hashes, metric semantics or population counts; deliberate configuration/index changes are identified by their hashes. See [retrieval.md](retrieval.md) for the exact command and limitations.
