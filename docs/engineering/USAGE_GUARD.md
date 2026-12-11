# Usage Guard

Work often stops at the account's 5-hour usage limit in Claude Code and Codex, and the agents that continue afterwards spend a lot re-checking state. The usage guard makes every agent persist its state shortly before the limit and lets the next run resume from those records. It acts automatically in every session of a project that has it installed; the user only opens a session as usual. The checkpoint format is in [SUBAGENT_DUTIES.md](SUBAGENT_DUTIES.md#usage-checkpoints); delegation rules are in [AI_ORCHESTRATION.md](AI_ORCHESTRATION.md#context-and-usage).

## Parts

| File | Role |
| --- | --- |
| `.claude/settings.json` | Registers the hook for `SessionStart`, `UserPromptSubmit`, `SubagentStart`, `SubagentStop` and `PostToolUse` (all tools, subagents included) |
| `.claude/hooks/usage_guard.py` | The hook: standard library only, about 60–85 ms per call including interpreter start (the shell start comes on top), never blocks, denies or asks, any error means no output |
| `.claude/hooks/usage_reader.py` | Detached reader: one read-only `/usage` reading from the signed-in Claude CLI, written to `%LOCALAPPDATA%\agent-usage\reading.json` |
| `.claude/hooks/setup_usage_reader.py` | One-time per-machine setup (below) |
| `.codex/hooks.json` | Registers the same hook for Codex with `--client codex` for the same five events (see [Codex](#codex)) |
| `.claude/hooks/usage_guard.json` | Optional, not shipped: `{"threshold": 90, "renotice_after_calls": 6, "max_notices": 3, "refresh_after_calls": 15, "max_refreshes": 5, "enabled": true}` (those are the defaults; `max_refreshes` 0 turns refresh and commit lines off); `.agent-local/usage/config.json` overrides it locally |

## How it works

- **One shared reading.** `reading.json` (`pct`, `resets_at`, `window`, `read_at`, `source`) is account-wide and shared by all projects and sessions. The hook starts the reader detached when the reading is missing, from an elapsed window, or older than 10 minutes below 70%, 4 minutes from 70%, 90 seconds from 85%. A lock file (pid and time, stale after 120 s) keeps one reader running; a failed reader is retried after 10 minutes or longer, and a reader that left no result within 120 s of its start (it died early) counts as failed. Each agent's state is updated under a short lock file; a call that cannot get it within about a second stays silent, so a notice is never duplicated. Any other writer of the same file, for example a statusline script on a plan that reports `rate_limits`, works too.
- **Every agent is handled on its own.** The hook records each agent as `<session>__<agent id or main>` under `.agent-local/usage/active/`. Within a window, usage only grows, so any reading of the current window at or above the threshold (default 90%) triggers the notice, however old.
- **The notice** reaches the calling agent through `additionalContext`. A subagent is told to write `.agent-local/checkpoints/<session>/<agent id>.md` now and keep it current; an orchestrator is told to write `orchestrator.md` (plan, accepted units with commit hashes, in-flight agents with their checkpoint paths, next steps), commit finished work, launch only planned units, record each new subagent (unit, agent id when known, checkpoint path) in `orchestrator.md` before or right after launching it, and continue. A new subagent that starts at or above the threshold is told so up front.
- **Read-only agents get no notice.** A subagent whose definition `.claude/agents/<agent_type>.md` has a `tools:` list without Write, Edit and NotebookEdit cannot write a checkpoint, so it gets neither the start notice nor limit notices; its result returns to the orchestrator, which records it. Bash alone does not make an agent writing (`reviewer` and `verifier` are read-only by role). The built-in `Explore` and `Plan` types count as read-only unless a project file of that name lists write tools or has no `tools:` line. An unknown type or a definition without a `tools:` line is treated as writing. The small frontmatter is parsed per call; nothing is cached.
- **Acknowledgement is automatic.** A checkpoint file newer than the notice counts as done. An agent that has not written one is noticed again after 6 more of its own tool calls, at most 3 notices per window. A new window re-arms every agent.
- **Refresh.** After the acknowledgement, the hook counts the agent's own tool calls since the checkpoint file's last modification; at `refresh_after_calls` (15) it adds one line asking to update the checkpoint (Done, Checks, Next step). A changed file time or a refresh line restarts the count; at most `max_refreshes` (5) lines per agent and window. For the orchestrator, a successful `git commit` in a Bash or PowerShell call after its notice adds one line asking to record the new commit hash and unit status in `orchestrator.md`; it counts against the same cap.
- **Resume.** At `SessionStart` (any source, so also `compact` and `resume`), and otherwise at the first prompt or tool call of a session, the hook lists checkpoints younger than 24 hours that still hold in-progress or not-started units, once per session, `orchestrator.md` first, at most 6 paths. A subagent checkpoint whose agent state is `done` (set at `SubagentStop`) is marked `(agent finished; its final state is in orchestrator.md and git)`, because its own file stays `in-progress`; with the state pruned there is no mark. Accepted-only and older checkpoints, and those of another session that is working right now (seen within 10 minutes), are left out. The agent reads them first, skips accepted units, and re-checks only in-progress units from their `Next step`.
- **Orchestrators wait.** An orchestrator that waits for subagents makes no tool call, so it receives its notice at its next call; the subagents are noticed independently meanwhile. Losing a small part of work is accepted.

## One-time setup per machine (Windows)

Run only with the user's consent. It creates `%LOCALAPPDATA%\agent-usage\` (override with `AGENT_USAGE_HOME`) with a private venv (`pywinpty==3.1.2`, `pyte==0.8.2`, `wcwidth==0.9.6`, `tzdata==2026.6`, checked 2026-12-03/04), a probe folder and `config.json`, then takes one live reading:

```powershell
python .claude/hooks/setup_usage_reader.py --dry-run
python .claude/hooks/setup_usage_reader.py [--expect-tz <IANA zone>] [--probe-dir <folder the CLI already trusts>]
```

The reading starts the signed-in CLI in the probe folder, which must be trusted by the CLI. The setup never edits `~/.claude.json` and never answers the trust dialog: if the folder is not trusted it prints the one manual step (open `claude` there once and accept) and stops. Re-running is safe. Without the setup, on other operating systems, or without a reading, the hook stays silent. After a CLI update, re-check with `<home>\venv\Scripts\python.exe -I .claude/hooks/usage_reader.py --echo-only` (types `/usage`, never presses Enter).

## What the reader does and refuses

- **Launch:** `claude --safe-mode --strict-mcp-config --tools ""` in the probe folder, every inherited `CLAUDE*`, `ANTHROPIC*`, `CCD_*` and `MCP_*` variable removed, auto-update off, through a pseudo-console. No `-p`, no model prompt, no credentials, no window focus.
- **Keys:** it types `/usage` only when exactly one input row is shown and no menu or dialog is on screen, presses Enter only when the input row is exactly `/usage`, then Escape and Ctrl+C, and always kills the process tree.
- **Fails closed** (no reading written, a failure recorded) on sign-in, trust or startup dialogs, a missing, ambiguous or weekly-only "Current session" block, malformed numbers, a timezone other than the configured one, a reset more than 5 hours ahead, a timeout or the CLI exiting. The same reset rounded by two CLI versions (22:49 and 22:50) is one window.

## Verified (2026-12-03/04, one Windows machine, Claude Code 2.1.336)

- Hook input in a subagent carries `agent_id` and `agent_type`; `session_id` is the parent's. `SubagentStop` adds `agent_transcript_path`.
- `PostToolUse` and `SubagentStart` `additionalContext` reached the subagent (its transcript shows both as system content), for foreground and background subagents alike. A subagent hands back through a tool that also fires `PostToolUse`; the guard skips it.
- A fully detached reader outlived its hook and wrote its result. In a disposable project, a subagent wrote its checkpoint after the notices and was acknowledged by file time.
- A small model can read hook text as unrelated to the user's request. The notice therefore says it is the standing project rule, and the rule lives in `AGENTS.md` and `SUBAGENT_DUTIES.md`.
- Live Desktop run through the registered POSIX command: the orchestrator and its executors wrote checkpoints after the notice; a resume session read them, skipped accepted units, found committed work through git and continued only the unfinished ones.
- `/usage` read: both CLI 2.1.211 and 2.1.336 parsed correctly; without the isolation flags 2.1.336 showed a startup dialog, which the reader refuses without sending keys.

## Codex

The same `usage_guard.py` serves Codex when started with `--client codex` from `.codex/hooks.json`. Notices, checkpoints, acknowledgement, refresh, commit lines and resume are the same, and so is `.agent-local/` (shared with Claude sessions of the project). The differences:

- **Reading.** Codex records its plan limits in its own session logs: each `token_count` event carries `rate_limits` with `used_percent`, `window_minutes` and `resets_at` (epoch seconds). The hook reads the end of the hook's `transcript_path` and of the newest logs under `$CODEX_HOME/sessions/` (default `~/.codex`) for today and the two days before, and uses the newest 5-hour window (`window_minutes` 300, `primary` or `secondary`) no older than 6 hours. There is no reader process, no setup and no operating-system limit; a Codex reading never mixes with the Claude `reading.json`, which belongs to another account. Without a reading the hook is silent.
- **Registration and trust.** Codex runs project hooks only in a trusted project and only after the user reviews and trusts them (`/hooks`); a changed hook needs a new review. `command` runs through a POSIX shell from the repository root found by `git rev-parse`; `commandWindows` runs `python -I -S .claude/hooks/usage_guard.py --client codex` relative to the session's working directory, so a Windows session started in a subfolder gets no notices.
- **Agents.** `SubagentStart` and `SubagentStop` carry `agent_id` and `agent_type`. Whether `PostToolUse` inside a subagent carries `agent_id` is not documented, so in Codex mode a call without `agent_id` whose `transcript_path` differs from the main session's (recorded at its first `SessionStart` or `UserPromptSubmit`) counts as a subagent with the id `t-<log name>`; without a recorded main transcript it counts as the main agent.
- **Read-only agents.** Codex has no per-agent tool list. A project agent in `.codex/agents/` whose `description` says "read-only", and the built-in `explorer` without a project file of that name, get no notice.
- **Shell tools.** The commit line also recognises Codex shell tool names and argv-form commands.

Verified offline only (2026-12-04): the reading format against one machine's Codex 0.173 session logs, and synthetic tests. Not verified: a live Codex run with the hooks trusted, hook firing and `additionalContext` delivery inside Codex subagents, and the `commandWindows` shell.

## Limits

- The Claude reader is Windows-only, depends on how the CLI renders `/usage`, and fails closed after a rendering change; the Claude hook is silent elsewhere. The Codex reading depends on the session-log format and is silent when it changes.
- Gemini CLI and Antigravity (AGY) have no verified local quota source for `usage_guard.py`, so no Gemini usage-guard hook is installed. Gemini sessions still share the `.agent-local/checkpoints/` format and persist or resume accepted units manually.
- The reading is account-wide and only as fresh as the last read; a jump past the threshold between reads is noticed at the next one. Statusline `rate_limits` was not available in Desktop in testing.
- A notice arrives at the agent's next tool call; an agent that only thinks, or waits, receives nothing until then. A model may still ignore a notice; the checkpoint is then missing and resume falls back to normal verification.
- Subagents run in an isolated worktree write checkpoints under that worktree's `.agent-local/`, which may be cleaned with it.
- What fires when Desktop continues by itself after the reset is not documented; the resume notice therefore also runs at the first prompt or tool call of a session, and the same session keeps its own context.
- `.agent-local/usage/` state older than 24 hours (agents) or 7 days (resume markers) is removed at `SessionStart`; checkpoints are never deleted by the guard.
