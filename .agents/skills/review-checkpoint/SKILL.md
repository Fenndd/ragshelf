---
name: review-checkpoint
description: Run multi-reviewer or multi-module reviews with resumable per-reviewer results, stale detection, compact reports and independent finding verification.
---

# Review Checkpoint

Use for a review split across reviewers or modules that may be interrupted (usage limit, session end) or may outlive edits. Skip for a single small review. Tool: `python .agents/skills/review-checkpoint/scripts/checkpoint.py` (`checkpoint.py` below; Python 3.9+, standard library). State lives in `.agent-local/reviews/<id>/`, local and ignored by Git.

1. **Fix the scope once.** `checkpoint.py init <id> --reviewer <role>... --unit <name>=<path>[,<path>] ... [--evidence <spec-path>]`. Units are batches or modules; evidence paths (requirements, the diff file) invalidate every result when they change. Re-running `init` with an identical scope is a no-op; a different scope needs a new id or `--reset`.
2. **Start each reviewer fresh and independent.** Give a new, non-forked reviewer (the `reviewer` preset) only the requirements, its unit, and its role, never the implementer's conclusion. It runs `checkpoint.py identity <id> <unit>` before reading and passes that value back on submit.
3. **Reviewer writes only its own result.** `checkpoint.py submit <id> --reviewer <r> --unit <u> --identity <value> --file result.json`, where `result.json` is `{"status":"complete|partial","findings":[{"file","line","reason","severity"}],"coverage":{"reviewed":[paths]|"all"},"artifact":"path to details, or null"}`. `complete` is accepted only if the reviewed paths cover the whole unit; otherwise the result is `partial` with the unreviewed files recorded. A clean `complete` result with no findings is a different state from `partial` or missing. Put long analysis in the artifact file, not in the result.
4. **Resume only what is missing.** `checkpoint.py status <id>` lists `todo` entries: `review` (no result), `resume` (partial; only the listed remaining files), `redo` (stale because the unit's files or evidence changed, or the result is unreadable). Complete current results are never repeated. A resumed reviewer submits only the remaining part; coverage and findings merge.
5. **Report compactly.** `checkpoint.py report <id>` returns verdict (`incomplete`, `findings`, `no-findings`), coverage counts, remaining work, findings as `file:line` plus reason, artifact paths, and findings that still `need independent verification`. `no-findings` is impossible while any pair is unfinished. Return this JSON, not logs or transcripts, to the orchestrator.
6. **Verify findings independently.** A different agent confirms or rejects each finding: `checkpoint.py verify <id> --finding <fid> --verdict confirmed|rejected --by <verifier>`. The raising reviewer cannot verify its own finding, and a verdict goes stale when sources change. Do not weaken this to save usage. The orchestrator's direct check of a finding from its cited lines counts as the independent verification (`--by orchestrator`); do not spawn a verifier for it.

After a usage-limit stop, continue in the same session first when it is still available and its context is small: it may hold finished handbacks that were never written here. When the context is large and the units are persisted, a fresh session that starts from the checkpoint files is cheaper, because a resume after the reset reads the whole context uncached. The files are also the fallback for a new client.

Claude Code can auto-continue a session after a usage limit resets, depending on version and session type (not in `-p`, background or scheduled runs). Check the installed version's documentation before relying on it. Nothing here enables or changes that setting; the checkpoint files make a manual or automatic resume cheap either way.
