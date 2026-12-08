# 0002 — Pipeline architecture: storage, identity, chunking, layering

- Status: accepted (2026-11-16, by the user; proposed 2026-11-15)
- Implements: [requirements](../requirements.md) R1–R8 with the models in [ADR 0001](0001-model-stack.md)
- Research: [Production RAG architecture](../research/reports/Production%20RAG%20architecture.md)

## Context

The prototype (see "Prototype review" below) stores each document as `chunks.json` + `embeddings.npy`, builds an in-memory FAISS index on every start, numbers documents and chunks by position, splits text with PDF heuristics, clusters chunks with HDBSCAN, and generates without citations or abstention. ADR 0001 fixes the models but not how documents, chunks, and indexes are stored, identified, versioned, or evaluated.

## Decision

### Layering

`src/ragshelf/` is a library with one module per stage behind a small interface: `parse`, `documents` (model and metadata), `chunking`, `embed`, `index` (dense + lexical), `retrieve` (fusion, rerank), `context`, `generate`, `llm` (cloud and local clients), `eval`, `trace`, `config`, `models` (load/unload lifecycle). A `ragshelf` console script exposes `ingest`, `search`, `ask`, and `eval`. The Streamlit app calls the same library functions and holds no pipeline logic. Nothing loads a model at import time.

### Configuration

One typed configuration (pydantic-settings) read from `ragshelf.toml` at the repository root, overridable by environment variables; secrets only in `.env`. The OpenRouter key is read from `OPENROUTER_API_KEY` (renamed from the prototype's `DEEPSEEK_API_KEY`). The hash of the effective configuration is written into the index manifest and every query trace.

### Document identity and incremental ingestion

- Source documents live as plain files anywhere under `data/library/` (subfolders allowed). An optional sidecar `<file name>.metadata.json` overrides extracted metadata (R6). `ragshelf ingest` scans this folder; the prototype's `data/inbox/<N>/` and `data/library/article_<N>/` layouts are retired.
- `doc_id`: the document's path relative to `data/library/`, with forward slashes. `content_hash`: sha256 of the file bytes. A moved or renamed file is a new document; the parse cache still avoids re-parsing it.
- Unchanged hash → skip; changed → delete the document's chunks and re-ingest; missing file → delete its chunks.
- Parser output is cached under `data/cache/parse/<content_hash>/<parser-version-and-settings>/`, so changing the chunker or embedder never re-runs MinerU.
- Chunk ID: `<doc_id>#<ordinal>-<first 8 hex of sha256(text)>`.

### Document-language metadata — clarification accepted 2026-11-19

The user confirmed that document language is optional metadata supplied only by the document's sidecar (`language` or `lang`). Without a usable sidecar language value, it stays unknown (`None`); no automatic document-language labels are generated. An explicit value has sidecar provenance, and unknown language has no source. This clarification concerns document metadata; query-language handling remains governed by ADR 0001.

R2 requires multilingual support and R6 requires automatic title, authors, year and DOI extraction; neither requires automatic document-language detection. Sidecar-only metadata avoids inferred labels on ambiguous or mixed-language content and preserves the existing optional language field. The [options analysis](../reviews/T006-language-detection-options-2026-11-19.md) records the alternatives and their limitations before this decision. This confirms the planned removal of `langdetect` below; resolving the remaining legacy chunker import and dependency removal follows the existing task plan. Recording this decision does not establish implementation or verification completion.

### Storage

- Dense index: LanceDB, embedded, one table holding chunk ID, text, embedded text, vector, and metadata (doc_id, title, authors, year, DOI, heading path, page span, language).
- Lexical index: `bm25s` (ADR 0001) over the same chunk IDs and the same embedded text, saved next to the table.
- Both live under `data/index/<index-id>/` with `manifest.json` (embedder ID and revision, dimension, query prompt name, chunker version and parameters, parser version, BM25 tokenizer, configuration hash). Any change to these creates a new index ID; `data/index/current` names the active one. Vectors from different embedders are never mixed.
- Rejected: FAISS files (no metadata, deletion, or versioning; the prototype already had to build a store around them); Qdrant local mode (positioned for development use); sqlite-vec (pre-1.0). sqlite-vec + FTS5 is the fallback if LanceDB fails on this machine.

### Chunking

- Split MinerU Markdown on headings, then recursively on paragraphs and sentences, target 512 tokens and maximum 800 measured with the harrier tokenizer, overlap 0–15% (tuned with the eval). Tables, equations, code blocks, and figure captions stay whole; sections under ~100 tokens merge into a neighbour.
- The heading path (`Title > 3 Methods > 3.2 Data`) is prepended to the embedded and BM25-indexed text and stored separately for display.
- The reference list is stored per document and is not chunked into the index.
- No clustering stage. LLM-written chunk prefixes and parent/child (small-to-big) retrieval are experiments after the evaluation baseline, adopted only if they improve the gold-set metrics.

### Retrieval and generation

- The query is translated to English (ADR 0001); both forms are kept. Dense (harrier, `web_search_query` prompt) and BM25 each return the top 100; fused with RRF (k = 60); the top 50 fused are reranked by Qwen3-Reranker; the top N by reranker score (default 8) go to context. Raw scores from different stages are never added together.
- Context assembly deduplicates, merges adjacent chunks of one document, enforces a token budget, orders by document and position, and labels each chunk `[S1]…[Sn]` inside delimiters that mark it as untrusted data.
- The answer cites labels; citations not present in the context are removed and reported. The system abstains when the best reranker score is below a threshold set from the eval or when the model reports insufficient evidence. The answer is written in the language of the original query.
- The generation path has no tools. The UI does not render remote images or links from answers.

### Evaluation and tracing

- Gold set in `data/eval/` (not tracked: it quotes copyrighted documents). Labels are documents with page or section spans, not chunk IDs. Each query exists in ru, sk, and en; 10–20% are unanswerable.
- Retrieval metrics per stage: recall@50 before reranking, recall@5/10, MRR, nDCG@10 after. Answer metrics: faithfulness, citation precision/recall, abstention accuracy, judged by a model different from the generator and calibrated on human-graded items.
- Every `search`/`ask` call appends one JSONL record to `data/traces/` with the fields listed in the research report §5.

### Models in GPU memory

A lifecycle manager loads one model at a time and frees VRAM after use. Ingestion runs stage by stage over the whole batch (parse all, then embed all). The local-mode swap strategy (llama-server for translation and generation vs. embedder and reranker) is measured in T013 and recorded here before it is fixed.

#### T013 local strategy measurements — 2026-12-08

The implementation candidate is sequential GPU swapping: an owned llama-server
translates, exits before Harrier loads, then Harrier exits before Qwen3-Reranker
loads. The reranker exits before generation restarts the server. Each Python
model runs in an owned local worker whose exit releases its CUDA context; the
parent registry does not initialize CUDA. CPU adapters do not acquire the GPU
registry. This strategy choice follows the measurements below; it does not
constitute final task acceptance or verify the unresolved no-spill criterion.

On Windows, workers and the owned native server are created atomically in a
private, noninheritable Job Object with kill-on-close and no breakaway flags.
`CreateProcessW` uses `PROC_THREAD_ATTRIBUTE_JOB_LIST` and an explicit standard
handle inheritance list; the job handle is excluded. Cleanup terminates and
drains the job even if its initial process already exited. A failed drain keeps
the adapter and GPU claim for retry. The creation-time association avoids the
[suspended-process assignment crash window](https://devblogs.microsoft.com/oldnewthing/20230209-00/?p=107812/).
The guarantee covers normally created descendants of these trusted processes,
not external GPU applications or service-mediated launches. Non-Windows workers
retain the previous direct-child subprocess behavior; no equivalent tree/crash
guarantee is claimed there.

The local venv executable is a uv 0.13.8 trampoline, rather than the official
CPython venv launcher initially considered during investigation. The observed
180-second timeout already removed its established worker; no orphan was
reproduced. However, the matching [uv launch code](https://github.com/astral-sh/uv/blob/0.13.8/crates/uv-trampoline/src/bounce.rs#L358)
starts its child before job assignment and acknowledges a forced-termination
gap. The new outer job addresses the stronger startup/descendant/owner-crash
ownership requirement without reconstructing the venv or changing model settings.

The reproducible harness is `python -m ragshelf.models.benchmark <restart|cpu>
<new-output-directory>`, using the project venv. It opens no document library or
index and uses no cloud service. The fixture asks in Russian how plants convert
sunlight into energy; 50 synthetic passages cycle between photosynthesis, Roman
roads/aqueducts, and bread fermentation. Each passage repeats its fact to 500
Qwen tokenizer tokens; top eight passages form the generation context. Both
models use bf16; CPU means CPU Harrier and reranker while the GPU LLM remains
loaded. The server uses the ADR 0001 16,384-token, one-slot command unchanged.

| Stage (seconds) | Sequential GPU restart | CPU embed/rerank, resident GPU LLM |
| --- | ---: | ---: |
| Start translation server | 7.209 | Completed; stage duration not retained in failed exploratory run |
| Translate | 1.077 | Completed |
| Stop server and load Harrier worker | 16.890 | CPU worker loaded; LLM retained |
| Embed one query | 0.631 | Completed |
| Unload Harrier worker | 1.724 | Completed |
| Load Qwen3 worker | 12.703 | Completed |
| Rerank 50 × 500-token passages | 2.440 | Failed at the 180-second RPC deadline |
| Unload Qwen3 worker | 1.324 | Timeout cleanup completed |
| Start generation server | 6.840 | Not reached |
| Generate (4,051 prompt / 38 completion tokens) | 2.967 | Not reached |
| Full successful path | **53.803** | **Not completed** |

These are one-run observations on this laptop, not throughput estimates. The
restart run excludes four explicit two-second loaded-idle telemetry holds
(8.002 seconds total) and excludes final shutdown. The Harrier load stage
includes stopping the translation server. Cold Python/model startup dominates
the successful path. The final restart uses the atomic Windows job boundary;
the earlier pre-boundary restart path was 55.276 seconds, and the CPU attempt
also preceded that boundary. These runs do not isolate the boundary's overhead;
the CPU strategy was rejected for the interactive path after its bounded failure,
not assigned an invented successful latency. CPU float32 and other thread/batch
settings were not evaluated.

The final restart run sampled `nvidia-smi` total GPU memory approximately every
0.25 seconds plus command latency: 184 observations, 25 impossible WDDM values
outside 0–6,144 MiB marked invalid. The largest valid observation was **5,406
MiB (5.279 GiB)**; initial observations were 819–825 MiB. Valid samples alone cannot
fill the invalid intervals. Windows CIM `GPUProcessMemory` counters also sampled
only owned process roots and their descendants, including the actual Python
interpreters beneath Windows venv launchers. The sampler waits 0.5 seconds after
each query; the effective interval includes CIM query time. It returned 21
per-process observations without query errors. Local/NonLocal and
Dedicated/Shared readings agreed in these observations.

| Owned stage | Peak dedicated/local MiB | Shared/non-local idle → inference MiB | Samples |
| --- | ---: | ---: | ---: |
| Translation llama-server | 5,248.957 | 104 → 104 | 3 |
| Harrier actual interpreter | 1,300.867 | 74 → 78 | 5 |
| Qwen3 actual interpreter | 1,510.867 | 74 → 78 | 6 |
| Generation llama-server | 5,250.957 | 104 → 104 | 7 |

The CPU attempt yielded 377 resident-server Windows observations, with peaks
5,248.957 MiB dedicated and 104 MiB shared. Its old sampler did not yet enumerate
worker descendants, so those counters cover the server only. Of its 628 NVIDIA
observations, 608 were invalid; no reliable complete CPU-path GPU peak is claimed.
The owned server and both Python worker processes exited after the timeout.

Counter values are interpreted as bytes, consistent with Microsoft's
[WDDM memory accounting explanation](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/),
then divided by 1,048,576 for MiB. Shared-system-memory allocations can be normal
host allocations; their presence alone does not establish pressure-induced VRAM
spill. The LLM's shared/non-local reading did not grow between loaded-idle and
inference samples, but the counters cannot distinguish every allocation's cause
or exclude unsampled transient migration. Therefore the measured dedicated peaks
are below 6 GiB, while **absence of shared-memory spill remains unverified**.
T013 criterion 3 remains open; its VRAM/no-spill requirement is unchanged.
Content-free run artifacts are local at `.agent-local/t013/restart-boundary/` and
`.agent-local/t013/cpu-1/`; these ignored logs are not repository evidence by
themselves, so the method, figures, failure, and limitations are recorded here.

## Prototype review

What changes and why, by module (state of commit `e4af34f`):

| Module | Problem | Action |
| --- | --- | --- |
| `scripts/process_sources.py` | Calls `split_references(raw_text)` but the function requires a second argument, so ingestion raises `TypeError`; numbers documents `article_N` by position; re-ingests the whole inbox on every run; `source` points to `references.txt`; runs on import. | Deleted (T001): it does not run and imports the clustering modules. Replaced by `ragshelf ingest` (T009). |
| `loaders/universal_loader.py` | PDF-only heuristics (columns, regex reference splitting) superseded by MinerU; pulls `pymupdf`, which conflicts with `onnxruntime-directml` (ADR 0001). | Replaced by `parse` and `documents` (T005–T006); deleted in T009 with `pymupdf` and `pdfplumber`. |
| `processing/chunker.py` | Drops every chunk `langdetect` does not classify as English, which contradicts R2; English-article-specific regex filters; `tiktoken` tokens instead of the embedder's tokenizer. | Replaced by `chunking` (T007); deleted in T009 with `langdetect` and `tiktoken`. |
| `processing/cluster_hdbscan.py`, `processing/chunk_clusterization.py` | Two overlapping clustering implementations; clustering is not a recognized way to form retrieval units; loads extra models. | Deleted (T001) with `hdbscan`. |
| `processing/token_counter.py` | Third copy of token counting. | Deleted (T001). |
| `embeddings/*` | English-only BGE + SciBERT concatenation. | Replaced by `embed` (T008); deleted in T009. |
| `store/dynamic_vector_store.py` | In-memory FAISS rebuilt each run; loads both embedders on every query; `KMP_DUPLICATE_LIB_OK` workaround; no persistence or deletion. | Replaced by `index` (T008); deleted in T009 with `faiss-cpu`. |
| `retrieval/reranker.py` | NLI entailment model used as a reranker; LLM reranking parses free text. | Replaced by Qwen3-Reranker (T013), deleted. |
| `llm/deepseek_llm.py` | No timeout or retries; HTTP errors are printed and returned as answer text; no local client. | Replaced by `llm` clients (T004). |
| `generation/rag_chain.py` | Concatenates chunks without labels; no citations, abstention, or injection boundary; a new client per call. | Replaced by `context` + `generate` (T016–T017), deleted. |
| `app/streamlit_app.py` | Indexes one uploaded PDF in memory, writes `temp.pdf` to the working directory, top-3 dense only, no citations. | Rewritten over the library (T019). |
| `legacy/`, `scripts/chunk_experiment.py` | Experiments not on any path. | Deleted (T001). |

## Consequences

- New dependencies: `lancedb`, `pydantic-settings`; `pytest` for development. `lancedb` 0.41.0 and `pylance` publish `cp310-abi3-win_amd64` wheels, so they are expected to install on Python 3.14; installation is verified in T008.
- Removed dependencies: `faiss-cpu`, `hdbscan`, `langdetect`, `pdfplumber`, `pymupdf`, `tiktoken`, and `scikit-learn` if nothing else needs it. Removing `faiss-cpu` and `hdbscan` also removes the reason Python 3.15 is blocked (README); that is rechecked after removal, not assumed.
- Between T009 and T019 the Streamlit app does not work; the CLI is the interface.
- Existing outputs in `data/library/article_*` are incompatible (ADR 0001) and are migrated in T005 after the user confirms it.

## T007 technical clarification — 2026-12-08

The orchestrator selected this clarification under the user's delegated technical
decision authority while implementing T007. The original decision above is kept
as history. Its document-wide ordinal ID conflicts with T007's section-local ID
stability when an edit adds or removes chunks; this clarification supersedes that
ID formula, without changing document identity or incremental re-ingestion.

Chunk IDs are `<doc_id>#<section_key>:<local_ordinal>-<first 8 hex of sha256(text)>`.
The document-wide `ordinal` remains a separate integer for reading order. Both
ordinals start at zero. A section key is `s-` plus the first 16 hex characters of
SHA-256 over UTF-8 compact JSON of its heading ancestry, represented as ordered
`[level, text, duplicate_sibling_occurrence]` entries. Occurrences start at zero
and count equal headings under the same ancestry; JSON preserves otherwise
ambiguous punctuation and boundaries. Text before the first heading uses the
reserved key `preamble`. A group formed by merging small adjacent sections uses
`g-` plus the first 16 hex of SHA-256 over compact JSON of the ordered member keys.
Local ordinals count chunks within that section or merged group.

ID locality is conditional on unchanged heading ancestry, duplicate occurrence,
and merge-group membership. A body edit that changes the chunk count in one
section/group does not change IDs in other unchanged groups. Renaming a heading
changes its descendants' section keys; inserting an equal sibling can renumber
later equal siblings. Crossing the small-section merge threshold can change IDs
in the affected groups and their merged neighbours. These are explicit identity
boundaries rather than a promise of unconditional section locality.

T007 serializes the normalized body as block texts joined by two newlines,
including headings and excluding the separately stored references. Chunk offsets
and removable overlap prefixes address that serialization. Token targets and
maximums count `text` with the local harrier tokenizer, without special tokens;
`embedded_token_count` separately measures heading-prefixed text. T008 must budget
that prefix and model-specific special tokens before embedding. A merged group's
display heading path is its first member's path; every heading remains in its
body text. Captions stay whole; if a caption alone exceeds the maximum, chunking
fails explicitly, since T007 permits oversize exceptions only for a single table,
equation, or code block.

## T009 technical clarification — 2026-12-08

The orchestrator selected this clarification under the user's delegated technical
decision authority after independent review reproduced configuration-switch
failures. Ingestion builds or updates the requested manifest version without
changing `data/index/current`. After all scanned documents have been handled
successfully and receipts have been written, ingestion atomically activates that
version. This final activation also runs when every document was skipped, so a
return from configuration A to B and back to the existing A selects A correctly.
Ordinary direct `IndexStore` mutations retain their existing immediate activation
behavior; ingestion opts into deferred activation and uses explicit `activate()`.

A failed preparation, embedding, or write does not activate a different requested
version. The previously active version remains selected while a failed candidate
keeps any completed generations/receipts for retry. A nonempty library whose
documents all fail cannot activate an empty candidate; a genuinely empty library
can successfully publish and activate an empty index without loading an embedding
model. Within an already active manifest version, successful document mutations
remain individually atomic and may be retained when a later document fails.
There is no whole-batch rollback guarantee. Activation never temporarily selects
a partial candidate and then restores the old pointer, and versions with different
manifests are never mixed.
