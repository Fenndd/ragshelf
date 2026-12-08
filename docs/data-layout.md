# data/

The repository-root `data/` directory holds local documents and everything derived from them. Everything under `data/` is ignored by Git: the documents are third-party copyrighted material, and the derived files (extracted text, chunks, embeddings, logs) contain their text. This layout description lives under `docs/`.

| Path | Contents |
| --- | --- |
| `library/` | Originals, scanned recursively by `ragshelf ingest` (or `--parse-only`). A sidecar is named `<complete original filename>.metadata.json`, for example `original.pdf.metadata.json`. JSON sidecars are not parsed as originals. T005 migration placed 21 unique PDFs and 21 byte-preserved sidecars at the root. |
| `cache/parse/<content-sha256>/<parser-key>/` | Reusable parse bundles: `markdown.md`, `content_list.json`, `manifest.json`, and any materialized assets. |
| `cache/parse/.parse.lock` | Operating-system lock used to serialize parsing batches. |
| `inbox/<N>/`, `library/article_<N>/` | Retired prototype paths. The user manually removed the 35 empty directories; their absence was verified on 2026-11-18. |
| `index/` | Versioned LanceDB/BM25 snapshots; `current` contains the active manifest-derived index ID. `.ingest.lock` serializes complete ingestion batches and `.writer.lock` serializes individual store mutations. |
| `index/<index-id>/` | `manifest.json`, `HEAD` naming the published generation, `ingest-state.json` with versioned document fingerprints and chunk IDs, and retained `generations/<generation-id>/`. |
| `index/<index-id>/generations/<generation-id>/` | `dense/` LanceDB table, `chunk_ids.json`, and `bm25/` lexical index (or `bm25-empty.json` when every chunk has an empty token vocabulary). Empty libraries need no BM25 artifact. |
| `traces/YYYY-MM-DD.jsonl` | One UTF-8 JSON record per search attempt, grouped by the UTC start date. Contains query text and retrieval measurements; local and ignored by Git. `ragshelf search --no-trace` skips writing. |
| `raw/` | Collected originals not yet queued for ingestion; excluded from the T005 migration. |
| `experiments/chunking/` | Per-document outputs of the removed prototype script `chunk_experiment.py`, kept as reference; excluded from the T005 migration. |
| `experiments/problem-cases/` | Documents on which extraction, reference splitting, or clustering failed, grouped by the problem observed; excluded from the T005 migration. |
| `cache/t005-verification/` | Local ignored logs and content-free validation summary for the completed 21-document parse and unchanged cache-hit rerun. |
| `migration-evidence/T005-2026-11-17.json` | Local, ignored migration evidence containing file/hash checks and the historical cleanup blocker. The subsequent 2026-11-18 cleanup verification is recorded in T005. |

## Search traces

`paths.traces` configures the trace directory (default `data/traces/`). Each search appends one line with `schema_version`, UTC `timestamp`, `configuration_hash` of the effective non-secret settings, `index_id`, `query` (original, English, language and translated flag), `candidates`, `result_ids`, `latency_seconds`, `status`, and `error_type`. The record uses an explicit field list; it does not serialize settings, credentials, document text, provider replies or exception messages. Queries themselves are retained, so traces are private local data.

Each candidate has a `chunk_id`, one-based `rank`, and `score`. Dense scores are raw cosine distances (lower is better); lexical scores are raw BM25 values (higher is better). Fusion scores are reciprocal-rank-fusion values, with the original `dense_rank` and `lexical_rank` (null when absent). Rerank scores are relevance values in [0, 1], with the candidate's original `fused_rank`. The trace retains every dense and lexical candidate and their full fused union, plus every scored candidate up to `retrieval.rerank_depth`; `result_ids` lists only the returned top `retrieval.context_top_n`. Later evaluation can inspect candidates beyond the displayed results.

Stage durations use monotonic elapsed seconds: `index_open`, `translation` (including local server startup when needed), `embedding_load` (including release of the translation server when switching to the embedder), `snapshot`, `query_embedding`, `dense`, `lexical`, `fusion`, `embedding_unload`, `reranker_load`, `rerank`, and `cleanup` (release of any remaining active model, including after failure). `total` covers the search and model cleanup, excluding JSONL serialization and append. Skipped stages are absent; started stages retain their elapsed time even on failure. Empty indexes have empty candidate lists. Failed searches retain available stage data with `status: "error"`, only the exception class in `error_type`, and null values for query translation/index identity when those steps did not complete. A trace write failure makes the command fail with a type-only diagnostic; it cannot guarantee a persisted record if storage is unavailable. `--no-trace` also suppresses failure records and never creates the trace directory.

## Parse cache

The content hash identifies the original bytes; the parser key hashes a descriptor of the effective format, parser/runtime versions, local parser settings, and rendering settings. HTML additionally records source location and consumed local resource identities. The parser key is independent of embedding, chunking, retrieval, and LLM settings. Identical inputs can reuse a bundle when their descriptors agree.

`content_list.json` contains records with nonnegative, zero-based `page_idx` values. UTF-8 `.md` and `.txt` pass through as text with logical page index 0; an empty text input produces an empty content list. `manifest.json` records the schema version, source hash, parser descriptor/key, and SHA-256 of each bundle artifact. Cache reuse validates these checksums, Markdown encoding, content-list page indexes, and unchanged inputs.

A miss parses a snapshot in a temporary sibling workspace and publishes a completed, validated bundle. A damaged existing bundle is preserved under an `.invalid-...` sibling name before replacement. Old content/parser versions are retained; T005 does not implement cache garbage collection. See [T005](../tasks/T005-document-scan-and-parse-cache.md) for checks and remaining acceptance work.

## Migration state

The approved file migration verified all 42 retained file hashes (21 PDFs and 21 metadata sidecars), then removed four duplicate original/metadata pairs, 12 prototype-derived files, and the empty old index manifest. The retained files total 24,002,856 bytes; removed files total 4,082,110 bytes. Fingerprints of `raw/`, `experiments/`, and the remaining `index/` state were unchanged. After automatic approval review blocked agent deletion, the user manually removed the 31 `inbox/<N>/` and four `library/article_<N>/` empty directories. Verification on 2026-11-18 confirmed that all 35 paths are absent, all 42 retained hashes still match the original migration evidence, and all 21 documents remain cache hits. Migration criterion 4 is verified.

T009 replaces the prototype store and removes its loaders, processing, embeddings, and store modules. Full ingestion uses the migrated originals in place and preserves originals and sidecars. Document receipts combine source and sidecar hashes, validated parse-bundle identity, model revision, and the index manifest; they are saved after index publication, so an interrupted run may repeat work but cannot mark unpublished work as complete. Ingestion defers changing `current` until the requested version completes successfully, including skip-only reactivation of an existing version. Failed candidates remain resumable without replacing a different active version; successful mutations within an already active version are individually atomic, not rolled back as a batch. Old parse bundles and index generations are retained; cleanup is not automatic.
