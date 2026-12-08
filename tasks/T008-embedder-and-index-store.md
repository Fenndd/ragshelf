---
id: T008
title: Add the embedder and the versioned index store
milestone: M2
status: review
depends_on: [T007]
area:
  - "src/ragshelf/embed/**"
  - "src/ragshelf/index/**"
  - "src/ragshelf/models/**"
  - "tests/embed/**"
  - "tests/index/**"
  - "tests/fakes.py"
  - "pyproject.toml"
  - "requirements.txt"
---

# T008 — Add the embedder and the versioned index store

## Goal

Store chunks, vectors, and a BM25 index under a versioned index directory that supports upsert and delete per document.

## Sources

- [Storage and models in ADR 0002](../docs/decisions/0002-pipeline-architecture.md)
- [Embedding and BM25 rows in ADR 0001](../docs/decisions/0001-model-stack.md)

## Scope

In scope: Install `lancedb`; record the installed version. Embedder for harrier (bf16, batched; passages without prompt, queries with `web_search_query`) with explicit load and unload. Index writer: LanceDB table and `bm25s` index over the same chunk IDs, `manifest.json`, `data/index/current`; upsert and delete by `doc_id`; a new index ID when manifest fields change. A deterministic fake embedder in `tests/fakes.py`. Minimal model lifecycle (load, free, `torch.cuda.empty_cache`).

Out of scope: The `ingest` command and deleting prototype modules (T009). Querying beyond a smoke test (T012).

## Acceptance Criteria

1. `lancedb` installs and imports on Python 3.14 in `venv/`.
2. With the fake embedder: upserting a document twice leaves one copy; deleting removes its rows from both indexes; a manifest change creates a new index directory.
3. A slow test embeds 3 fixture passages with harrier and finds the expected one first for an English and a Russian query.
4. VRAM returns to its pre-load level (±100 MiB) after unload, measured with `nvidia-smi`.

## Checks

- `venv/Scripts/python.exe -m pytest tests/embed tests/index`
- `venv/Scripts/python.exe -m pytest -m slow tests/embed`
- `nvidia-smi --query-gpu=memory.used --format=csv` before load, after load, after unload.

## Open Questions

None

## Result

Implemented by the Tier 2 working default (`gpt-6.1-sol`, medium effort). Independent
review completed after the confirmed empty-BM25 and request-write timeout findings
were fixed. The timeout fix review found no remaining issue and independently
confirmed bounded failure and owned-child/thread cleanup. Awaiting user acceptance;
acceptance has not been granted.

- `src/ragshelf/embed/` provides explicit load/unload, local-only harrier bf16
  batching, unprompted passages and `web_search_query` queries. It counts the
  complete prompt, heading-prefixed passage and special tokens before encoding,
  rejecting overlong input instead of silently truncating. The local effective
  limit is 32,768 tokens, above T007's measured maximum 3,530 content tokens.
- `src/ragshelf/models/` enforces one cooperating in-process model owner. Harrier
  owns a dedicated local worker; unload closes and joins only that worker. The
  worker uses local UTF-8 pipes and one monotonic deadline for sending and
  receiving a request. A stalled write is interrupted by stopping the owned
  child before pipe closure; sender and reader threads are joined. Cleanup
  failures retain model ownership until a successful retry. No document text is
  sent to a service.
- `src/ragshelf/index/` stores complete LanceDB/BM25 generations and publishes
  the paired result through an atomic `HEAD` replacement. The manifest hashes
  all version fields; `current` selects the active manifest directory. Upserts
  replace a whole document; deletes rebuild both indexes. Embedder ID, artifact
  content revision, query prompt and vector dimension must match the manifest.
  Metadata and reading order survive persistence. Empty lexical vocabularies
  have an explicit marker rather than artificial searchable terms.
- `tests/fakes.py` adds a deterministic fake embedder. Tests cover replacement,
  deletion, changed manifests, persistence, failed rebuilds, writer locking,
  input rejection, worker failure/EOF/timeout, cleanup, reload and local Unicode
  transport. `pyproject.toml` and `requirements.txt` record LanceDB and the newly
  installed dependencies.

Acceptance criteria:

1. **Verified:** `lancedb==0.42.1` installs and imports in the project venv on
   Python 3.14.10. Newly installed transitive dependencies are `deprecation==2.1.0`,
   `lance-namespace==0.13.0`, and `lance-namespace-urllib3-client==0.13.0`.
2. **Verified:** fake-embedder tests confirm idempotent replacement, deletion from
   both indexes and a new directory when supported manifest fields change.
3. **Verified:** the real slow test embeds three synthetic fixture passages and
   ranks the expected passage first for English and Russian queries, both by
   cosine similarity and through LanceDB.
4. **Verified:** `nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits`
   measured 1,147 MiB before load, 2,433 MiB after load and 1,160 MiB after unload
   (difference +13 MiB). The worker process exited; no unrelated process was
   stopped.

Lifecycle implementation rationale: a cold in-process CUDA run retained more
than the allowed 100 MiB after model references were removed, garbage collection
and `torch.cuda.empty_cache()`. A tiny bf16 matrix multiplication alone reproduced
1,214 → 1,376 → 1,374 MiB and retained CUDA/cuBLAS workspace allocations. The
orchestrator approved an owned-worker implementation so unload releases the
CUDA context itself. The acceptance measurement above uses the raw pre-load
baseline, without CUDA warm-up.

Checks: targeted fast tests pass (24 tests, one slow test deselected); the real
slow test passes (one test). The complete fast suite passes (793 tests, two slow
tests deselected). `git diff --check` passes. Local diagnostic logs are under
`.agent-local/` (`t008-slow.log` and `t008-full.log`).

Limitations: writes rebuild the complete dense and lexical snapshot; old and
failed unpublished generations remain on disk for later compaction. One writer
per index root is enforced with an exclusive lock file; after an abnormal writer
exit a stale lock requires operator inspection. The ownership registry covers
cooperating adapters in this process, not external GPU applications. Model files
must remain immutable during an adapter's lifetime. No ingest command, production
library indexing, or retrieval beyond smoke checks is included in T008.
