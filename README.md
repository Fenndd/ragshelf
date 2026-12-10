# ragshelf

Retrieval-augmented generation (RAG) over a personal library of text documents.

The project began as an unfinished prototype of a knowledge base of scientific articles. It is being turned into a general RAG project for PDF and other text documents. The ingestion pipeline scans originals, reuses local parse caches, normalizes documents, chunks with the harrier tokenizer, and persists harrier vectors and BM25. Hybrid retrieval (dense and BM25 fused with reciprocal rank fusion, then a reranker) is available as `ragshelf search`, and `ragshelf eval retrieval` measures it on a multilingual gold set; the local baseline is in [docs/evaluation/baseline.md](docs/evaluation/baseline.md). The grounded answer-generation core exists, but `ragshelf ask` is not wired up yet. Task state is in [STATUS.md](STATUS.md). The Streamlit app is unavailable until T019; use the CLI.

## Layout

| Path | Contents |
| --- | --- |
| `src/ragshelf/` | The Python package. |
| `src/ragshelf/parse/` | Document scan, content hashes, local MinerU adapter, and checksummed parse cache. |
| `src/ragshelf/documents/` | Normalized document blocks, reference separation, and local metadata extraction with sidecar overrides. |
| `src/ragshelf/chunking/` | Structure-aware chunks measured with the local harrier tokenizer. |
| `src/ragshelf/embed/` | Explicitly owned local harrier embedding worker. |
| `src/ragshelf/index/` | Versioned LanceDB dense and BM25 snapshots. |
| `src/ragshelf/ingest.py` | Incremental ingestion coordination and receipts. |
| `src/ragshelf/retrieve/` | Query path: query translation, dense and BM25 hybrid search, reciprocal rank fusion, and reranking. |
| `src/ragshelf/models/` | Owned lifecycle of loaded models (embedding and reranker workers, local llama-server). |
| `src/ragshelf/trace.py` | Local JSONL search traces; see [data layout](docs/data-layout.md#search-traces). |
| `src/ragshelf/context.py`, `src/ragshelf/generate/`, `src/ragshelf/prompts/` | Context assembly, the grounded answer-generation core, and versioned prompts. |
| `src/ragshelf/eval/` | Gold set loading and retrieval evaluation; see [docs/evaluation/](docs/evaluation/retrieval.md). |
| `src/ragshelf/llm/` | Chat clients behind one interface: the DeepSeek platform (default cloud provider), OpenRouter (alternative cloud provider), and llama-server (local). |
| `src/ragshelf/generation/` | Prototype paragraph drafting, to be removed when `ask` is integrated ([T017](tasks/T017-grounded-answers.md)). |
| `src/ragshelf/app/` | Streamlit user interface. |
| `src/ragshelf/cli.py` | The `ragshelf` command-line interface; see [Commands](#commands). |
| `src/ragshelf/config.py`, `ragshelf.toml` | Typed configuration and its file; see [Configuration](#configuration). |
| `tests/` | pytest tests. |
| `docs/engineering/` | Development process and AI-assistant policies. |
| `data/` | Local documents and derived data; not published. See [data layout](docs/data-layout.md). |
| `models/` | Locally downloaded model weights and caches (MinerU, Hugging Face, GGUF, NLTK data); not published. |
| `.tools/` | Project-local third-party binaries (llama.cpp `llama-server`); not published. |
| `docs/decisions/` | Technical decisions (ADRs): the [model stack](docs/decisions/0001-model-stack.md), the [pipeline architecture](docs/decisions/0002-pipeline-architecture.md), and the [DeepSeek platform as the cloud route](docs/decisions/0003-deepseek-platform-cloud-route.md) (all accepted). |
| `docs/research/` | Research notes and reports behind the decisions. |
| `docs/requirements.md` | Confirmed product requirements. |
| `ROADMAP.md`, `tasks/` | Planned milestones and task files ([format](docs/engineering/TASK_FORMAT.md)). |

Code reads data paths relative to the repository root, so run it from there. `ragshelf ingest` builds or updates the whole library index. `ragshelf ingest --parse-only` runs only the scan/cache stage. The retired prototype loaders, chunker, embeddings, and FAISS store have been removed.

## Commands

Run everything with the project's interpreter in `venv/`, from the repository root (PowerShell):

```powershell
venv\Scripts\ragshelf.exe --help        # the console script
venv\Scripts\python.exe -m ragshelf --help   # the same through the module
```

The CLI has five subcommands: `ingest`, `search`, `ask`, `eval`, and `inspect`. `inspect` works over the parse cache without loading any model: `ragshelf inspect <doc_id>` prints a document's metadata (with the source of each value) and its heading outline, and `ragshelf inspect --all` prints one full record per library document. It needs the cache from the stage below. The ingestion commands are:

```powershell
venv\Scripts\ragshelf.exe ingest
venv\Scripts\ragshelf.exe ingest --parse-only
```

It scans `paths.library` (default `data/library/`) recursively and writes to `paths.cache/parse` (default `data/cache/parse/`). Each supported original receives a path-based `doc_id` and SHA-256. Sidecar JSON, unsupported files, Office lock files, symbolic links, and junctions are skipped. Supported formats follow the installed MinerU registry; UTF-8 `.md` and `.txt` pass through without MinerU and use logical page index 0.

Parsing runs locally in process. PDF/image inputs use MinerU's `standard` tier; Office, HTML, and EPUB use the installed kit's native `flash` dispatch. The adapter disables remote VLM use and rejects enabled LLM-aided remote features. HTML identity includes its source location and the local resources actually consumed by the native converter. Cache identity includes the source bytes, format, parser/runtime versions, and parser/render settings; changing embedding or retrieval settings does not invalidate parsing.

The command prints per-document cache hit, parsed, or failed status and a total. Exit 0 means no failures; exit 1 means a batch or document failure. A valid cache hit verifies bundle checksums and does not load the MinerU model runtime. A miss parses a source snapshot, validates output and unchanged inputs, and publishes the completed bundle; runtime ownership and GPU cache are released after a parsing batch. See [data layout](docs/data-layout.md) for artifacts and [T005](tasks/T005-document-scan-and-parse-cache.md) for verification and current limitations.

Full ingestion reports added, updated, removed, skipped, failed, parsed, and embedded chunk counts, plus stage times. Only changed documents are normalized, chunked, and embedded. Receipts include source bytes, sidecar bytes, the validated parse bundle, model revision, and configuration. Changing a sidecar updates that document; removing an original deletes its dense and lexical chunks. An unchanged run performs no parsing or embedding and loads no GPU model. Parsing finishes before the embedding worker loads; the worker loads once for the changed batch and exits before index writes. Metadata extraction is local and makes no cloud calls.

Indexes are versioned by their complete manifest; changed model, parser/runtime, chunker, or configuration settings select a new index. Parse bundles remain reusable. Requested index versions are activated only after a complete successful batch, including a skip-only return to a previously built version. A failed rebuild preserves the previous active version; its completed candidate work can resume on retry. Successful document updates within an already active version remain individually atomic, without a whole-batch rollback guarantee. A nonempty all-failed library cannot activate an empty candidate. Failed documents retain their previous chunks and are retried; documents with no indexable body fail explicitly. Interrupted writes can repeat work safely because receipts are published after index mutations. Ingestion uses an exclusive `.ingest.lock`; a leftover lock after a killed process requires checking for active ingestion before removal. Old index generations remain on disk; automatic compaction is not implemented.

Retrieval and evaluation:

```powershell
venv\Scripts\ragshelf.exe search "<query>"            # add --no-trace to skip the local trace
venv\Scripts\ragshelf.exe eval retrieval               # options: --gold, --output, --baseline
```

`search` translates the query to English when needed, runs hybrid retrieval and reranking, prints the top chunks and appends a local trace ([data layout](docs/data-layout.md#search-traces)). `eval retrieval` runs the gold set in every language and reports recall, MRR and nDCG per stage ([method](docs/evaluation/retrieval.md), [baseline](docs/evaluation/baseline.md)). `ask` and answer evaluation (`eval` without a mode) are still placeholders: they print "not implemented yet" and exit with code 2 until their tasks in [ROADMAP.md](ROADMAP.md) are implemented.

Tests use pytest, installed by the `dev` extra (`pip install -e ".[dev]"`; already pinned in `requirements.txt`):

```powershell
venv\Scripts\python.exe -m pytest           # fast tests; tests marked `slow` are deselected
venv\Scripts\python.exe -m pytest -m slow   # tests that load real models
```

## Configuration

`src/ragshelf/config.py` defines every setting with its default: data and model paths, model IDs, chunking and retrieval parameters, and the cloud and local LLM routes. The defaults are the values decided in the ADRs. A value is taken from the first place that sets it:

1. an environment variable `RAGSHELF_<SECTION>__<KEY>`, for example `RAGSHELF_RETRIEVAL__RRF_K=30`;
2. [ragshelf.toml](ragshelf.toml) at the repository root, which lists every key commented out;
3. the default.

Unknown keys are errors. Relative paths are taken from the repository root, whatever the working directory is. `config_hash()` returns a SHA-256 of all settings and identifies a pipeline setup.

The LLM route is `llm.route` (`cloud` or `local`); the cloud route uses the provider named by `llm.cloud_provider`: `deepseek` (default, [ADR 0003](docs/decisions/0003-deepseek-platform-cloud-route.md)) or `openrouter`.

Secrets are not settings: `load_secrets()` reads `DEEPSEEK_API_KEY` and `OPENROUTER_API_KEY` from the process environment or `.env`, and they are not part of the hash. Only the key of the provider in use is needed. The remaining prototype modules are switched over as their replacement tasks are implemented.

## Dependencies

Everything runs from inside the project: the interpreter (Python 3.14.10) lives in `.python/`, and `venv/` is created from it, so nothing is installed system-wide. Neither folder is published.

`pyproject.toml` lists the direct dependencies; `requirements.txt` pins the exact versions installed in `venv/` (torch built for CUDA 13.0), with `ragshelf` itself installed in editable mode. The retired FAISS, PyMuPDF, pdfplumber, langdetect, and tiktoken dependencies are removed. Python 3.15 compatibility of the remaining stack has not been evaluated; the verified environment remains Python 3.14.10.

The selected models and tools are recorded in [docs/decisions/0001-model-stack.md](docs/decisions/0001-model-stack.md) together with measurements on the development PC. The ingestion and retrieval pipelines use the selected local parser, harrier embedder and Qwen3 reranker. Integration of answer generation remains tracked in the roadmap.

Secrets go in `.env`; copy `.env.example`.

## License

MIT, see [LICENSE](LICENSE). Third-party dependencies, models, and the bundled skills under `.agents/skills/` keep their own licenses.
