---
id: T009
title: Wire the ingest command and remove the replaced prototype
milestone: M2
status: review
depends_on: [T008]
area:
  - "src/ragshelf/ingest.py"
  - "src/ragshelf/index/__init__.py"
  - "tests/index/test_store.py"
  - "docs/decisions/0002-pipeline-architecture.md"
  - "src/ragshelf/cli.py"
  - "tests/test_ingest.py"
  - "tests/test_cli.py"
  - "tests/test_app_startup.py"
  - "tests/parse/test_runtime.py"
  - "src/ragshelf/app/streamlit_app.py"
  - "src/ragshelf/loaders/**"
  - "src/ragshelf/processing/**"
  - "src/ragshelf/embeddings/**"
  - "src/ragshelf/store/**"
  - "pyproject.toml"
  - "requirements.txt"
  - "README.md"
  - "docs/data-layout.md"
  - "docs/decisions/0001-model-stack.md"
  - "tasks/T009-ingest-command.md"
---

# T009 — Wire the ingest command and remove the replaced prototype

## Goal

Make `ragshelf ingest` build and update the index for the whole library, and delete the prototype modules it replaces.

## Sources

- [Requirements R1, R6, R7](../docs/requirements.md)
- [ADR 0002](../docs/decisions/0002-pipeline-architecture.md)

## Scope

In scope: `ragshelf ingest`: scan → parse (cached) → documents → chunks → embed (one model load for the batch) → write; reports added/updated/removed/skipped and per-stage time. Delete `loaders/`, `processing/`, `embeddings/`, `store/`; remove `faiss-cpu`, `pymupdf`, `pdfplumber`, `langdetect`, `tiktoken`; refresh `requirements.txt`. README notes that the Streamlit app is unavailable until T019. Check `onnxruntime` providers after removing `pymupdf` and update ADR 0001's note.

Authorized scope extension: update CLI/startup checks for the implemented command and replace the actual Streamlit entrypoint with an explicit unavailable message until T019, preserving environment initialization. Replace the slow parser smoke PDF generator with the existing pypdf dependency because PyMuPDF is removed. Add deferred publication activation and explicit activation to IndexStore, preserving default direct-store behavior; test configuration switching, failed candidates and retry. The dated T009 clarification in ADR 0002 records final activation and per-document failure policy. Remove the now-unused `pymupdf4llm` and `pymupdf_layout` companions, which otherwise require the removed `pymupdf` distribution; keep unrelated dependencies.

Out of scope: Retrieval and generation.

## Acceptance Criteria

1. A full run over `data/library/` completes and every document has chunks in the index.
2. A second run reports 0 parsed and 0 embedded.
3. Editing one sidecar re-indexes that document only; deleting a file removes its chunks.
4. The deleted packages are absent from `pyproject.toml`, `requirements.txt`, and `venv/`.
5. `onnxruntime.get_available_providers()` includes `DmlExecutionProvider`.
6. An integration test with fakes covers add, change, delete, and skip.

## Checks

- `venv/Scripts/python.exe -m pytest tests/test_ingest.py`
- `venv/Scripts/ragshelf.exe ingest` twice, then after editing and deleting one test document.
- `venv/Scripts/python.exe -c "import onnxruntime as o; print(o.get_available_providers())"`

## Open Questions

None

## Result

Implemented, locally verified and independently reviewed with no remaining findings. Status is `review`; acceptance has not been granted.

Delegated implementation: Tier 2, `sol_medium_lean` (`gpt-6.1-sol`, medium reasoning).

Changed files and behavior:

- `ingest.py` and `cli.py` wire whole-library scan, cached local parsing, local metadata/document construction, chunking, one owned harrier worker per changed batch, and paired dense/lexical writes. Output contains totals and stage times. Receipts hash source bytes, sidecar bytes, the validated parse manifest and index identity; unchanged documents are not rebuilt or embedded. Originals and sidecars are never modified.
- `index/__init__.py` adds opt-in deferred activation and explicit `activate()`, preserving default direct-store activation. Ingestion selects the requested version only after a complete successful batch, including skip-only reactivation. Failed candidates remain resumable without replacing a different active version. Successful mutations in an already active version remain individually atomic; there is no whole-batch rollback. ADR 0002 records this clarification.
- The replaced `loaders/`, `processing/`, `embeddings/`, and `store/` directories are removed. `pyproject.toml` removes the five specified prototype dependencies, and `requirements.txt` records the refreshed installed environment with a portable editable project entry.
- The Streamlit entrypoint preserves environment initialization and displays an unavailable message. README and data layout explain the CLI, receipts, versioned snapshots, failures and retained generations. CLI/startup checks reflect this behavior; the slow parser fixture generator uses existing pypdf instead of removed PyMuPDF.

Acceptance criteria:

1. **Verified:** the real library run completed with 21 added documents, 2,155 embedded chunks, zero failures and zero parsed documents (all parse bundles reused). Every scanned document is represented in the index. Total wall time was 177.537 s; stage times were scan 0.169 s, parse 0.783 s, documents 2.115 s, chunks 23.188 s, embed 134.619 s, write 11.582 s. All 42 original and sidecar hashes remained unchanged.
2. **Verified:** the second real-library CLI run completed in 5.457 s with 21 skipped, zero parsed and zero embedded chunks; document/chunk/embed stage times were zero. A final installed-CLI check against the corrected activation sources completed in 4.601 s with the same 21 skipped / zero parsed / zero embedded / zero failed counters. Preflight receipts and requested manifest matched; afterward the active manifest still matched the requested configuration, all 21 documents / 2,155 chunks remained indexed, and all 42 original and sidecar hashes still matched the existing pre-ingestion snapshot.
3. **Verified:** isolated actual-CLI synthetic runs returned the expected add, skip, one-document sidecar update, and removal counts with zero failures. The sidecar update parsed zero documents and embedded one chunk; deletion parsed and embedded zero. Index rows and changed metadata were checked. Only a unique workspace-contained temporary library/cache/index was edited and removed; production documents and sidecars were untouched.
4. **Verified:** `faiss-cpu`, `pymupdf`, `pdfplumber`, `langdetect`, and `tiktoken` are absent from dependency declarations, the refreshed requirements snapshot and installed distribution/import inventories. Approved companion removals were `pymupdf4llm==2.1` and `pymupdf_layout==2.1`; `pip check` is clean after removal.
5. **Verified:** the installed ONNX Runtime reports `DmlExecutionProvider` and `CPUExecutionProvider` after package removal, without repair or runtime reinstallation.
6. **Verified:** fake integration tests exercise add, body/sidecar changes, skip, delete, model ownership, failure retention, configuration changes, A → B → A reactivation without model loading, one/all failed configuration rebuilds, retry/resume, write failure, a nonempty all-failed first build and genuinely empty libraries. Store tests cover deferred publication, explicit reactivation and default API compatibility.

Checks:

- `venv/Scripts/python.exe -m pytest tests/test_ingest.py` — passed; the final combined ingestion/store check passed 24 cases.
- `venv/Scripts/python.exe -m pytest -q` — final corrected sources passed 804 tests, two slow tests deselected (38.31 s).
- `venv/Scripts/ragshelf.exe ingest` — two production-library runs and four isolated synthetic CLI runs passed as described above. The activation correction is covered by fake integrations and a final installed-CLI unchanged-library run (4.601 s, 21 skipped, no parsing/embedding/model load); the accepted real embedding measurements were preserved without another GPU run.
- `venv/Scripts/python.exe -c "import onnxruntime as o; print(o.get_available_providers())"` — providers verified as above.
- `venv/Scripts/python.exe -m pip check` — no broken requirements. Removed distribution/import inventories were checked independently of pip's resolver.
- The revised synthetic PDF fixture was generated and read with pypdf; expected text was verified. The slow MinerU smoke was not rerun.
- Independent reviews: cleanup/documentation fix unit returned no findings at source fingerprint `820850f13640deb5`; activation fix unit returned no findings at source fingerprint `168df4bbdcfd4171`. The activation reviewer reported 35 targeted tests and independently verified receipt-save/activation-failure retry handling.

Limitations: both `onnxruntime` and `onnxruntime-directml` remain pinned and own 317 overlapping installed paths, including different binaries. The requirements header restores the provider check and conditional pinned DirectML repair; a fresh requirements installation has not been tested. Full snapshot rebuilding and retained old/unpublished generations follow T008; compaction is not implemented. Empty-body documents fail explicitly rather than claiming successful indexing. No cloud calls, paid calls, unrelated process termination, external publication or commits were performed.

Local ignored evidence: `.agent-local/t009/real-summary.json`, `.agent-local/t009/synthetic-summary.json`, `.agent-local/t009/final-unchanged-summary.json`, and `.agent-local/checkpoints/t009/t009.md`. Raw logs and production-file fingerprints remain local and untracked.
