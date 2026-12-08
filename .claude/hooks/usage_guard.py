"""Usage guard hook (stdlib only, fast, never blocks, denies or asks; any error means no output and exit 0).

Registered in the project's `.claude/settings.json` for SessionStart, UserPromptSubmit, SubagentStart, SubagentStop and
PostToolUse. PostToolUse and SubagentStart also fire inside subagents with `agent_id`/`agent_type`, and their
`additionalContext` reaches the subagent (verified, see docs/engineering/USAGE_GUARD.md).

On every call it (1) registers the calling agent, (2) starts the detached `usage_reader.py` when the shared account-wide
reading is missing or stale, (3) tells each agent once (re-noticed a few times) to write its checkpoint when the 5-hour
usage reaches the threshold (not read-only agents, which cannot write one), (4) reminds it to refresh a stale checkpoint
(and the orchestrator after a `git commit`), and (5) tells a new session once to read unfinished checkpoints.
State lives in `<project>/.agent-local/` (ignored by Git); the reading is shared by all projects in
`%LOCALAPPDATA%\\agent-usage\\reading.json`:
  {"pct": 91.0, "resets_at": <epoch>, "window": "5h-<epoch>", "read_at": <epoch>, "source": "cli-usage"}
Any other writer (for example a user's statusline script) may produce the same file; `window` may be omitted.

With `--client codex` (registered in `.codex/hooks.json`) the same logic serves Codex: the reading comes from the
`rate_limits` of the newest `token_count` event in Codex's own session logs (`$CODEX_HOME/sessions`, the hook's
`transcript_path` first), so no reader process or setup is needed; read-only agents are `.codex/agents/*.toml` files
whose description says "read-only", and the built-in `explorer`.
"""
import calendar
import json
import os
import re
import sys
import time

DEFAULTS = {"threshold": 90.0, "renotice_after_calls": 6, "max_notices": 3, "refresh_after_calls": 15,
            "max_refreshes": 5, "enabled": True}
INTERVALS = ((85.0, 90), (70.0, 240), (0.0, 600))  # (pct at least, seconds between reads)
LOCK_STALE = 120
FAIL_BACKOFF = 600
DAY = 24 * 3600
LIVE_SECONDS = 600
HANDBACK_TOOLS = ("SubagentHandback",)
STATUS = re.compile(r"^[\s>*_-]*Status\**[ \t]*:[ \t]*([^\n]*)$", re.I | re.M)  # the whole value; only exactly `accepted` is done
SPAWN_STALE = 120  # a spawned reader that left no result after this long counts as a failed attempt
STATE_LOCK_STALE = 3
STATE_LOCK_WAIT = 1.0
FORMAT_DOC = "docs/engineering/SUBAGENT_DUTIES.md#usage-checkpoints"
WRITE_TOOLS = ("write", "edit", "notebookedit")
BUILTIN_READ_ONLY = ("Explore", "Plan")  # built-in agent types without file-writing tools
COMMIT = re.compile(r"\bgit\s+commit\b")
SHELL_TOOLS = ("Bash", "PowerShell", "shell", "local_shell", "exec_command", "unified_exec")
FINISHED = "(agent finished; its final state is in orchestrator.md and git)"
CLIENTS = ("claude", "codex")
CODEX_BUILTIN_READ_ONLY = ("explorer",)
CODEX_TAIL = 512 * 1024  # bytes read from the end of a Codex session log when looking for the newest rate_limits
CODEX_MAX_AGE = 6 * 3600  # a Codex reading older than this is not used
FIVE_HOURS = 300  # minutes


def safe(value):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(value))[:80] or "x"


def agent_home(env=None):
    env = os.environ if env is None else env
    if env.get("AGENT_USAGE_HOME"):
        return env["AGENT_USAGE_HOME"]
    if env.get("LOCALAPPDATA"):
        return os.path.join(env["LOCALAPPDATA"], "agent-usage")
    return os.path.join(os.path.expanduser("~"), ".agent-usage")


def store(root):
    return os.path.join(root, ".agent-local", "usage")


def checkpoint_dir(root, sid):
    return os.path.join(root, ".agent-local", "checkpoints", safe(sid))


def checkpoint_path(root, sid, aid):
    return os.path.join(checkpoint_dir(root, sid), (safe(aid) if aid else "orchestrator") + ".md")


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def atomic_write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{time.monotonic_ns()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, sort_keys=True)
    for i in range(20):  # Windows: a reader may hold the target briefly
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.02 * (i + 1))
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise PermissionError(path)


def log(root, record, once_key=None):
    """One line per notable decision (names and decisions only, no content). Never raises."""
    try:
        d = store(root)
        os.makedirs(d, exist_ok=True)
        if once_key:
            marker = os.path.join(d, f".logged-{safe(once_key)}")
            if os.path.exists(marker):
                return
            open(marker, "w").close()
        p = os.path.join(d, "hook.jsonl")
        if os.path.exists(p) and os.path.getsize(p) > 200_000:
            os.replace(p, p + ".1")
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": round(time.time(), 3), **record}, sort_keys=True) + "\n")
    except OSError:
        pass


def num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def load_config(root):
    """Defaults, then the optional committed `.claude/hooks/usage_guard.json`, then the local `.agent-local/usage/config.json`."""
    cfg = dict(DEFAULTS)
    for path in (os.path.join(root, ".claude", "hooks", "usage_guard.json"), os.path.join(store(root), "config.json")):
        d = read_json(path) or {}
        if num(d.get("threshold")) and 1 <= d["threshold"] <= 100:
            cfg["threshold"] = float(d["threshold"])
        for key, low in (("renotice_after_calls", 1), ("max_notices", 1), ("refresh_after_calls", 1), ("max_refreshes", 0)):
            if isinstance(d.get(key), int) and not isinstance(d[key], bool) and d[key] >= low:
                cfg[key] = d[key]
        if isinstance(d.get("enabled"), bool):
            cfg["enabled"] = d["enabled"]
    return cfg


def codex_home(env=None):
    env = os.environ if env is None else env
    return env.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def iso_epoch(value):
    try:
        return float(calendar.timegm(time.strptime(value[:19], "%Y-%m-%dT%H:%M:%S")))  # the log's UTC timestamp
    except (TypeError, ValueError):
        return None


def codex_logs(data, chome, now):
    """The hook's own transcript first, then the newest session logs of today and the two days before (account-wide)."""
    found = []
    tp = data.get("transcript_path")
    if isinstance(tp, str) and tp and os.path.isfile(tp):
        found.append(tp)
    for back in (0, 1, 2):
        day = os.path.join(chome, "sessions", time.strftime("%Y/%m/%d", time.localtime(now - back * DAY)))
        try:
            names = [os.path.join(day, n) for n in os.listdir(day) if n.endswith(".jsonl")]
        except OSError:
            continue
        found += sorted(names, key=lambda n: mtime(n) or 0, reverse=True)[:3]
    return list(dict.fromkeys(found))[:6]


def codex_limit(line):
    """(read_at, pct, resets_at) of the 5-hour window in one Codex `token_count` log line, or None."""
    try:
        event = json.loads(line)
        limits = event["payload"]["rate_limits"]
        read_at = iso_epoch(event.get("timestamp"))
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(limits, dict) or read_at is None:
        return None
    for key in ("primary", "secondary"):
        w = limits.get(key)
        if isinstance(w, dict) and w.get("window_minutes") == FIVE_HOURS and num(w.get("used_percent")) \
                and num(w.get("resets_at")) and 0 <= w["used_percent"] <= 100:
            return read_at, float(w["used_percent"]), float(w["resets_at"])
    return None


def codex_reading(data, chome, now):
    """The newest 5-hour reading in Codex's session logs, in the shape of `read_reading`; None when there is none."""
    best = None
    for path in codex_logs(data, chome, now):
        try:
            with open(path, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - CODEX_TAIL))
                lines = f.read().decode("utf-8", "replace").splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            if '"rate_limits"' in line and '"token_count"' in line:
                hit = codex_limit(line)
                if hit:
                    if best is None or hit[0] > best[0]:
                        best = hit
                    break
    if best is None or now - best[0] > CODEX_MAX_AGE:
        return None
    read_at, pct, resets_at = best
    return {"pct": pct, "resets_at": resets_at, "read_at": read_at, "window": f"5h-{int(resets_at) // 60}",
            "source": "codex-log"}


def read_reading(home):
    d = read_json(os.path.join(home, "reading.json"))
    if not d or not all(num(d.get(k)) for k in ("pct", "resets_at", "read_at")) or not 0 <= d["pct"] <= 100:
        return None
    d = dict(d)
    if not isinstance(d.get("window"), str) or not d["window"]:
        d["window"] = f"5h-{int(d['resets_at'])}"
    return d


def interval_for(pct):
    return next(seconds for floor, seconds in INTERVALS if pct >= floor)


def needs_read(reading, now):
    """True when there is no reading for the current window or it is older than the adaptive interval."""
    if reading is None or reading["resets_at"] <= now:
        return True
    return not -60 <= now - reading["read_at"] < interval_for(reading["pct"])


def venv_python(home):
    return os.path.join(home, "venv", "Scripts", "python.exe")


def reader_ready(home, hooks_dir, windows):
    return bool(windows and os.path.isfile(venv_python(home)) and os.path.isfile(os.path.join(home, "config.json"))
                and os.path.isfile(os.path.join(hooks_dir, "usage_reader.py")))


def failed_recently(home, now):
    """True while the failure backoff (10 min per consecutive failure, at most 1 h) is running. A failure is a refused
    reading recorded by the reader, or a spawn that left no result within SPAWN_STALE (the reader died before main())."""
    last = read_json(os.path.join(home, "last_attempt.json")) or {}
    spawn = read_json(os.path.join(home, "last_spawn.json")) or {}
    at, fails = None, 1
    if num(spawn.get("at")) and not (num(last.get("at")) and last["at"] >= spawn["at"]) and now - spawn["at"] >= SPAWN_STALE:
        at = spawn["at"]
        fails = spawn["unresolved"] if isinstance(spawn.get("unresolved"), int) and spawn["unresolved"] >= 1 else 1
    elif not last.get("ok", True) and num(last.get("at")):
        at = last["at"]
        fails = last["fails"] if isinstance(last.get("fails"), int) and last["fails"] >= 1 else 1
    return at is not None and now - at < min(FAIL_BACKOFF * fails, 3600)


def record_spawn(home, now):
    """Written before the reader starts; the reader's own last_attempt.json (at or after this time) resolves it."""
    last = read_json(os.path.join(home, "last_attempt.json")) or {}
    prev = read_json(os.path.join(home, "last_spawn.json")) or {}
    open_before = 0
    if num(prev.get("at")) and not (num(last.get("at")) and last["at"] >= prev["at"]):
        open_before = prev["unresolved"] if isinstance(prev.get("unresolved"), int) else 1
    atomic_write_json(os.path.join(home, "last_spawn.json"), {"at": now, "unresolved": open_before + 1})


def lock_ts(path):
    held = read_json(path)
    ts = held.get("ts") if held else None
    if num(ts):
        return ts
    try:
        return os.path.getmtime(path)  # empty or corrupt body (being written, or damaged): the file time decides
    except OSError:
        return 0


def break_stale(path, now, stale):
    """Remove a stale lock without deleting a fresh one it did not read: rename it away first (atomic, so one process
    gets it), then look at what was actually taken; a fresh lock is put back. True when the path is free to retry."""
    grave = f"{path}.{os.getpid()}.{time.monotonic_ns()}.stale"
    try:
        os.replace(path, grave)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    taken_fresh = now - lock_ts(grave) < stale
    if taken_fresh:
        try:
            os.link(grave, path)
        except OSError:
            pass
    try:
        os.remove(grave)
    except OSError:
        pass
    return not taken_fresh


def take_lock(path, now, stale, pid=None, wait=0.0):
    """Exclusive lock file (pid, timestamp, token), stale after `stale` seconds, waiting at most `wait` seconds.
    Returns a token, or None when it is held."""
    pid = os.getpid() if pid is None else pid
    token = f"{pid}-{time.monotonic_ns()}"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    t0 = time.monotonic()
    while True:
        elapsed = time.monotonic() - t0
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if now + elapsed - lock_ts(path) >= stale and break_stale(path, now + elapsed, stale):
                continue
            if elapsed >= wait:
                return None
            time.sleep(0.01)
            continue
        except OSError:
            return None
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps({"pid": pid, "ts": now + elapsed, "token": token}))
        return token


def drop_lock(path, token):
    held = read_json(path)
    if held and held.get("token") == token:
        try:
            os.remove(path)
        except OSError:
            pass


def acquire_lock(home, now, pid=None):
    """Single-flight reader across all projects and sessions: a lock file stale after LOCK_STALE seconds."""
    return take_lock(os.path.join(home, "reader.lock"), now, LOCK_STALE, pid)


def release_lock(home, token):
    drop_lock(os.path.join(home, "reader.lock"), token)


def spawn_reader(home, hooks_dir, token):
    """Start the detached reader (Windows only). It outlives the hook process."""
    import subprocess
    cmd = [venv_python(home), "-B", "-I", os.path.join(hooks_dir, "usage_reader.py"), "--home", home, "--token", token]
    base = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, cwd=home)
    try:
        subprocess.Popen(cmd, creationflags=base | 0x01000000, **kw)  # CREATE_BREAKAWAY_FROM_JOB
    except OSError:
        subprocess.Popen(cmd, creationflags=base, **kw)  # the surrounding job object forbids breakaway


def fmt_left(seconds):
    minutes = max(0, int(seconds // 60))
    return f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"


def active_dir(root):
    return os.path.join(store(root), "active")


def session_subagents(root, sid, now):
    """Subagents of this session seen recently and not finished: [(agent_id, agent_type)]."""
    found = []
    d = active_dir(root)
    try:
        names = os.listdir(d)
    except OSError:
        return found
    for name in sorted(names):
        if not name.startswith(safe(sid) + "__") or not name.endswith(".json"):
            continue
        st = read_json(os.path.join(d, name)) or {}
        if st.get("role") == "subagent" and not st.get("done") and num(st.get("seen_at")) and now - st["seen_at"] < 1800:
            found.append((str(st.get("agent_id")), str(st.get("agent_type"))))
    return found


def limit_notice(root, sid, aid, reading, now, start=False):
    left = fmt_left(reading["resets_at"] - now)
    head = (f"[usage guard {time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime(now))}] Account 5-hour usage is "
            f"{reading['pct']:g}% (resets in about {left}). Standing project rule for every agent (AGENTS.md, usage "
            f"limits), part of your task:")
    fields = ("`Field: value` lines Unit, Status (accepted|in-progress|not-started), Done (files, commit hashes), "
              "Checks (command -> result), Next step, Updated (UTC time as above)")
    if aid:
        path = checkpoint_path(root, sid, aid)
        if start:
            return (f"{head} As your first action write your checkpoint to {path} with {fields} (Status in-progress or "
                    f"not-started), then update it after each finished step; format: {FORMAT_DOC}. Work in small steps; "
                    f"do not stop or ask. "
                    f"(No file-writing tool: put these fields in your final result.)")
        return (f"{head} Write your checkpoint to {path} NOW with {fields}; format: {FORMAT_DOC}. Then continue in small "
                f"steps and update it after each finished step. Do not stop or ask. "
                f"(No file-writing tool: put these fields in your final result.)")
    path = checkpoint_path(root, sid, None)
    kids = session_subagents(root, sid, now)
    flight = ""
    if kids:
        shown = ", ".join(f"{k[:8]} ({t})" for k, t in kids[:8])
        flight = (f" In-flight subagents seen in this session: {shown}; their checkpoints are in "
                  f"{checkpoint_dir(root, sid)}.")
    return (f"{head} Write your checkpoint to {path} NOW, one block per unit with {fields}: the plan, accepted units with "
            f"commit hashes, in-flight agents with their checkpoint paths, next steps; format: {FORMAT_DOC}.{flight} "
            f"Commit finished accepted work per repository rules, launch only planned units and record each new subagent "
            f"(unit, agent id when known, checkpoint path) in orchestrator.md before or right after launching it, then "
            f"continue. Do not stop or ask. "
            f"After the reset, or in a fresh session, read the checkpoints first and do not re-verify accepted units.")


def mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def frontmatter_tools(root, atype):
    """The tool names in the `tools:` frontmatter of `.claude/agents/<atype>.md`: a list, or None when the file or the
    list is missing (the agent then inherits every tool). Parses one small file; flow (`a, b`) and block (`- a`) lists."""
    try:
        with open(os.path.join(root, ".claude", "agents", safe(atype) + ".md"), "r", encoding="utf-8", errors="replace") as f:
            head = f.read(8192).splitlines()
    except OSError:
        return None
    if not head or head[0].strip() != "---":
        return None
    for i, line in enumerate(head[1:], 1):
        if line.strip() == "---":
            return None
        m = re.match(r"tools[ \t]*:(.*)$", line, re.I)
        if not m:
            continue
        value = m.group(1).strip()
        if not value:
            items = []
            for nxt in head[i + 1:]:
                b = re.match(r"\s*-\s*(.+)$", nxt)
                if not b:
                    break
                items.append(b.group(1))
            value = ",".join(items)
        names = [re.split(r"[(\s]", x.strip(" \t'\"[]"), maxsplit=1)[0].lower() for x in value.split(",")]
        names = [x for x in names if x]
        return names or None
    return None


def codex_agent_description(root, atype):
    """The `description` of the project Codex agent named `atype` (file name or `name` field), '' without a
    description, None when no project file defines it."""
    d = os.path.join(root, ".codex", "agents")
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".toml"))
    except OSError:
        return None
    names.sort(key=lambda n: n != safe(atype) + ".toml")
    for n in names:
        try:
            with open(os.path.join(d, n), "r", encoding="utf-8", errors="replace") as f:
                text = f.read(16384)
        except OSError:
            continue
        name = re.search(r'^name\s*=\s*["\']([^"\']*)["\']', text, re.M)
        if (name.group(1) if name else n[:-5]) != atype:
            continue
        desc = re.search(r'^description\s*=\s*["\']([^"\'\n]*)["\']', text, re.M)
        return desc.group(1) if desc else ""
    return None


def read_only_agent(root, atype, client="claude"):
    """True for a subagent that cannot write a checkpoint: its definition lists tools and none of Write, Edit,
    NotebookEdit (Bash alone does not count), or it is the built-in Explore or Plan with no project file giving it
    write tools. Its result returns to the orchestrator, which records it."""
    if not atype:
        return False
    if client == "codex":  # Codex has no per-agent tool list: the project file's description declares the role
        desc = codex_agent_description(root, atype)
        if desc is None:
            return atype in CODEX_BUILTIN_READ_ONLY
        return "read-only" in desc.lower()
    tools = frontmatter_tools(root, atype)
    if tools is None:
        return atype in BUILTIN_READ_ONLY and not os.path.isfile(os.path.join(root, ".claude", "agents", safe(atype) + ".md"))
    return not any(t in WRITE_TOOLS for t in tools)


def agent_step(st, root, sid, aid, reading, cfg, now, event, data=None, atype=None, client="claude"):
    """Decide the limit, refresh or commit notice for one agent; mutates its state. Returns notice text or None."""
    if not reading or reading["resets_at"] <= now or reading["pct"] < cfg["threshold"]:
        return None
    if aid and read_only_agent(root, atype, client):
        return None  # cannot write a checkpoint; its result returns to the orchestrator
    wins = st.setdefault("windows", {})
    w = wins.setdefault(reading["window"], {"n": 0, "notice_at": None, "calls": 0, "acked": False})
    for stale in list(wins)[:-3]:
        del wins[stale]
    if event == "SubagentStart":
        if w["n"]:
            return None
        w.update(n=1, notice_at=now, calls=0)
        return limit_notice(root, sid, aid, reading, now, start=True)
    path = checkpoint_path(root, sid, aid)
    commit = False
    if not aid and w["n"] and data and data.get("tool_name") in SHELL_TOOLS:
        cmd = (data.get("tool_input") or {}).get("command") if isinstance(data.get("tool_input"), dict) else None
        if isinstance(cmd, list):  # Codex may pass argv, for example ["bash", "-lc", "git commit ..."]
            cmd = " ".join(str(x) for x in cmd)
        commit = isinstance(cmd, str) and bool(COMMIT.search(cmd))
    if not w["acked"]:
        if w["n"] == 0:
            w.update(n=1, notice_at=now, calls=0)
            return limit_notice(root, sid, aid, reading, now)
        done_at = mtime(path)
        if done_at is not None and done_at >= w["notice_at"]:
            w.update(acked=True, rm=done_at, rc=0)  # automatic acknowledgement: a checkpoint written after the notice
            return None
        w["calls"] += 1
        if w["calls"] >= cfg["renotice_after_calls"] and w["n"] < cfg["max_notices"]:
            w.update(n=w["n"] + 1, notice_at=now, calls=0)
            return limit_notice(root, sid, aid, reading, now)
        if commit and w.get("refreshes", 0) < cfg["max_refreshes"]:
            w["refreshes"] = w.get("refreshes", 0) + 1
            return commit_line(path)
        return None
    # acknowledged: keep the checkpoint current (a refresh line after N own calls without a change, or after a commit)
    m = mtime(path)
    if m != w.get("rm"):
        w.update(rm=m, rc=0)
        return None
    w["rc"] = w.get("rc", 0) + 1
    if w.get("refreshes", 0) >= cfg["max_refreshes"]:
        return None
    if commit:
        w.update(refreshes=w.get("refreshes", 0) + 1, rc=0)
        return commit_line(path)
    if m is not None and w["rc"] >= cfg["refresh_after_calls"]:
        w.update(refreshes=w.get("refreshes", 0) + 1, rc=0)
        return f"[usage guard] Update your checkpoint {path} (Done, Checks, Next step) if it changed."
    return None


def commit_line(path):
    return f"[usage guard] Commit made: record the new commit hash and unit status in {path}."


def unfinished_checkpoints(root, now, skip_sessions=()):
    """[(mtime, relative path, unfinished units)] for checkpoints younger than 24 h with non-accepted units."""
    base = os.path.join(root, ".agent-local", "checkpoints")
    found = []
    try:
        sessions = os.listdir(base)
    except OSError:
        return found
    for s in sessions:
        if s in skip_sessions:
            continue
        d = os.path.join(base, s)
        try:
            names = [n for n in os.listdir(d) if n.endswith(".md")]
        except OSError:
            continue
        for n in names:
            p = os.path.join(d, n)
            m = mtime(p)
            if m is None or now - m > DAY:
                continue
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read(65536)
            except OSError:
                continue
            states = [x.strip(" *_`").lower() for x in STATUS.findall(text)]
            open_units = sum(x != "accepted" for x in states) if states else 1  # template line, unknown or no value: unfinished
            if open_units:
                found.append((m, os.path.relpath(p, root).replace(os.sep, "/"), open_units))
    return sorted(found, reverse=True)


def live_sessions(root, now, own):
    """Sessions with an agent seen in the last 10 minutes: their checkpoints are live work, not a run to resume."""
    live = set()
    d = active_dir(root)
    try:
        names = os.listdir(d)
    except OSError:
        return live
    for name in names:
        st = read_json(os.path.join(d, name)) or {}
        if st.get("session_id") and st["session_id"] != own and num(st.get("seen_at")) and now - st["seen_at"] < LIVE_SECONDS \
                and not st.get("done"):
            live.add(safe(st["session_id"]))
    return live


def agent_finished(root, rel):
    """True when the checkpoint `.agent-local/checkpoints/<session>/<agent id>.md` belongs to a subagent whose state
    (written at SubagentStop) is done. A pruned or missing state, and orchestrator.md, give False."""
    parts = rel.split("/")
    if len(parts) < 2 or not parts[-1].endswith(".md") or parts[-1] == "orchestrator.md":
        return False
    st = read_json(os.path.join(active_dir(root), f"{parts[-2]}__{parts[-1][:-3]}.json")) or {}
    return st.get("done") is True and st.get("role") == "subagent"


def resume_notice(root, sid, now, reset):
    """Once per session (again after SessionStart): list unfinished checkpoints from an earlier run."""
    marker = os.path.join(store(root), "resume", safe(sid) + ".json")
    if not reset and os.path.exists(marker):
        return None
    items = unfinished_checkpoints(root, now, live_sessions(root, now, sid))
    items.sort(key=lambda i: (not i[1].endswith("/orchestrator.md"), -i[0]))  # orchestrator records first, then newest
    atomic_write_json(marker, {"checked_at": now, "listed": [i[1] for i in items[:6]]})
    if not items:
        return None
    lines = "; ".join(f"{p} ({n} unfinished){' ' + FINISHED if agent_finished(root, p) else ''}" for _, p, n in items[:6])
    return (f"[usage guard] Unfinished checkpoints from an earlier run exist (younger than 24 h): {lines}. If they belong "
            f"to this task, read them first: units with Status accepted and a commit hash are not re-verified; re-check "
            f"only in-progress units from their recorded Next step. If your task is unrelated, ignore them. "
            f"Format: {FORMAT_DOC}.")


def prune(root, now):
    """Drop this guard's own old state (active-agent records older than 24 h, resume markers older than 7 days)."""
    for sub, age in (("active", DAY), ("resume", 7 * DAY)):
        d = os.path.join(store(root), sub)
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            m = mtime(os.path.join(d, n))
            if m is not None and now - m > age:
                try:
                    os.remove(os.path.join(d, n))
                except OSError:
                    pass


def update_agent(data, root, spath, sid, aid, atype, event, reading, cfg, now, client="claude"):
    """The locked part of one hook call: register the agent, mark it done, resume and limit notices. Returns [notice]."""
    st = read_json(spath) or {"session_id": sid, "agent_id": aid, "role": "subagent" if aid else "main",
                              "agent_type": atype, "first_seen": now, "windows": {}}
    if event == "SubagentStop":
        if os.path.exists(spath):
            st["done"] = True
            atomic_write_json(spath, st)
        return []
    dirty = not os.path.exists(spath) or now - st.get("seen_at", 0) > 60 or st.get("done")
    st["seen_at"], st["done"] = now, False
    notices = []
    if event == "SessionStart":
        prune(root, now)
    if not aid and event in ("SessionStart", "UserPromptSubmit", "PostToolUse"):
        note = resume_notice(root, sid, now, reset=event == "SessionStart")
        if note:
            notices.append(note)
            log(root, {"decision": "resume_notice", "event": event})
    if event in ("PostToolUse", "SubagentStart") and data.get("tool_name") not in HANDBACK_TOOLS:
        before = json.dumps(st.get("windows"), sort_keys=True)
        note = agent_step(st, root, sid, aid, reading, cfg, now, event, data, atype, client)
        if note:
            notices.append(note)
            log(root, {"decision": "limit_notice", "event": event, "role": st["role"], "pct": reading["pct"]})
        dirty = dirty or before != json.dumps(st.get("windows"), sort_keys=True) or any(
            w.get("n") and not w.get("acked") for w in st["windows"].values())
    if dirty:
        atomic_write_json(spath, st)
    return notices


def codex_subagent_id(root, sid, event, data):
    """Codex: an agent id for a call without `agent_id` whose transcript is not the main session's. The main transcript
    is the first one seen at SessionStart or UserPromptSubmit; without it every such call is the main agent's."""
    tp = data.get("transcript_path")
    if not isinstance(tp, str) or not tp:
        return None
    path = os.path.join(store(root), "codex-main", safe(sid) + ".json")
    main = (read_json(path) or {}).get("transcript_path")
    if main is None and event in ("SessionStart", "UserPromptSubmit"):
        atomic_write_json(path, {"transcript_path": tp})
        return None
    if main is None or os.path.normcase(main) == os.path.normcase(tp):
        return None
    return "t-" + safe(os.path.splitext(os.path.basename(tp))[0])[-36:]


def handle(data, root, home=None, now=None, spawn=None, windows=None, hooks_dir=None, client="claude", chome=None):
    """Process one hook input; returns the hook output dict or None. Pure of stdout; injectable for tests."""
    if client not in CLIENTS:
        return None
    now = time.time() if now is None else now
    home = agent_home() if home is None else home
    windows = (os.name == "nt") if windows is None else windows
    hooks_dir = hooks_dir or os.path.dirname(os.path.abspath(__file__))
    event, sid = data.get("hook_event_name"), data.get("session_id")
    if event not in ("SessionStart", "UserPromptSubmit", "SubagentStart", "SubagentStop", "PostToolUse") \
            or not isinstance(sid, str) or not sid:
        return None
    aid = data.get("agent_id") if isinstance(data.get("agent_id"), str) and data.get("agent_id") else None
    atype = data.get("agent_type") if isinstance(data.get("agent_type"), str) else None
    cfg = load_config(root)
    if not cfg["enabled"]:
        return None
    if client == "codex":
        if not aid:
            aid = codex_subagent_id(root, sid, event, data)
        reading = codex_reading(data, codex_home() if chome is None else chome, now)
        can_read = False  # Codex writes its own readings into its session logs; there is no reader to start
    else:
        reading = read_reading(home)
        can_read = reader_ready(home, hooks_dir, windows)
    spath = os.path.join(active_dir(root), f"{safe(sid)}__{safe(aid or 'main')}.json")
    if reading is None and not can_read:
        log(root, {"decision": "no_reading_source", "client": client, "windows": windows},
            once_key="no_reading_source_" + client)
        return None  # nothing to read and nothing to spawn (not set up, or not Windows): silent, no state written

    notices = []
    lock_path = spath + ".lock"  # one agent's state and resume marker are read-modify-written under this short lock
    token = take_lock(lock_path, time.time(), STATE_LOCK_STALE, wait=STATE_LOCK_WAIT)
    if token:  # not acquired: skip silently, no notice is better than a duplicate
        try:
            notices = update_agent(data, root, spath, sid, aid, atype, event, reading, cfg, now, client)
        finally:
            drop_lock(lock_path, token)

    if can_read and needs_read(reading, now) and not failed_recently(home, now):
        token = acquire_lock(home, now)
        if token:
            try:
                record_spawn(home, now)
                (spawn or spawn_reader)(home, hooks_dir, token)
                log(root, {"decision": "reader_started", "event": event})
            except Exception as exc:  # noqa: BLE001 - never fail the hook
                release_lock(home, token)
                log(root, {"decision": "reader_start_failed", "error": type(exc).__name__}, once_key="reader_start_failed")
    if not notices:
        return None
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": "\n".join(notices)}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    client = argv[argv.index("--client") + 1] if "--client" in argv[:-1] else "claude"
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(data, dict):
            return
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        out = handle(data, root, client=client)
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception:  # noqa: BLE001 - a guard must never disturb the session
        pass


if __name__ == "__main__":
    main()
    sys.exit(0)
