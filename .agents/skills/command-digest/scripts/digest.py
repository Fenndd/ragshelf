#!/usr/bin/env python3
"""Project-local command digest: capture, observe, scaffold, verify, reuse (stdlib only).

`run -- <argv>` executes the exact argv without a shell, keeps the full merged
stdout/stderr in a local log, prints quiet output unchanged and a bounded summary
for noisy output, and returns the command's exit status. It records content-free
observations (executable name and a salted hash; no arguments, no output). After repeated noisy runs of the exact same
command (a local salted hash of argv and working directory), `scaffold` registers a project-local wrapper that `verify` checks
and that later `run`/`wrap` calls reuse. Nothing here installs hooks or edits
global settings, and nothing executes a command read from a log.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LOCAL_DIR = ".agent-local/command-digest"
REGISTRY = ".agents/command-wrappers.json"
NOISY_LINES, NOISY_BYTES = 80, 16384
MIN_NOISY_RUNS = 2
HEAD, TAIL, MAX_SIGNAL, LINE_CAP, SUMMARY_CAP = 5, 30, 40, 300, 6000
RETAIN_DAYS, RETAIN_MB, MAX_OBS = 14, 50, 2000
PROFILES = ("tail", "signal", "dedupe")
SIGNAL = re.compile(
    r"(?i)\b(error|errors|fail|failed|failure|failures|fatal|exception|traceback|panic|"
    r"denied|cannot|unable|timeout|timed out|assertion\w*)\b|^E\s|\bFAILED\b")
SECRET = re.compile(
    r"(?i)((?:token|secret|passw(?:or)?d|api[_-]?key|authorization|bearer)\S*\s*[=:]\s*)\S+"
    r"|\b(?:ghp_|github_pat_|sk-|AKIA)[A-Za-z0-9_\-]{8,}")
ARG_SECRET = re.compile(r"(?i)(token|secret|passw|api[_-]?key|authorization|bearer|credential)")
EXE = re.compile(r"^[a-z0-9][a-z0-9._+-]{0,39}$")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


def find_root(start: Path) -> Path:
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return start


def label(argv: list[str]) -> str:
    """Executable name only. Positional arguments can be private, so they are never part of a label."""
    exe = re.sub(r"\.(exe|cmd|bat|com)$", "", os.path.basename(argv[0].replace("\\", "/")).lower())
    return exe if EXE.match(exe) else "command"


def rel_cwd(root: Path, cwd: Path) -> str | None:
    """Working directory relative to the project root ('.' for the root), None when outside it."""
    try:
        return cwd.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.local = root / LOCAL_DIR
        self.registry_path = root / REGISTRY

    def salt(self) -> str:
        path = self.local / "salt"
        if not path.exists():
            atomic_write(path, secrets.token_hex(16))
        return path.read_text(encoding="utf-8").strip()

    def identity(self, argv: list[str], cwd: Path | None = None) -> str:
        """Local salted identity of the exact argv in its working directory; reveals neither."""
        where = cwd or Path.cwd()
        rel = rel_cwd(self.root, where)
        place = rel if rel is not None else "abs:" + str(where.resolve())
        blob = json.dumps([argv, place], ensure_ascii=True)
        return hashlib.sha256((self.salt() + "\0" + blob).encode("utf-8", "replace")).hexdigest()[:16]

    def observations(self) -> list[dict]:
        path = self.local / "observations.jsonl"
        rows = []
        if path.exists():
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue  # ignore a torn line
        return rows

    def observe(self, row: dict) -> None:
        self.local.mkdir(parents=True, exist_ok=True)
        with open(self.local / "observations.jsonl", "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, separators=(",", ":")) + "\n")

    def registry(self) -> dict:
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) and isinstance(data.get("wrappers"), dict) else {"wrappers": {}}
        except (OSError, ValueError):
            return {"wrappers": {}}

    def save_registry(self, data: dict) -> None:
        atomic_write(self.registry_path, json.dumps(data, indent=2, sort_keys=True) + "\n")

    def prune(self) -> None:
        logs = self.local / "logs"
        if logs.is_dir():
            files = sorted((p for p in logs.glob("*.log")), key=lambda p: p.stat().st_mtime)
            cutoff = time.time() - RETAIN_DAYS * 86400
            for path in list(files):
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
                    files.remove(path)
            total = sum(p.stat().st_size for p in files)
            while files and total > RETAIN_MB * 1048576:
                total -= files[0].stat().st_size
                files.pop(0).unlink(missing_ok=True)
        rows = self.observations()
        if len(rows) > MAX_OBS or any(" " in str(r.get("sig", "")) for r in rows):
            for r in rows:  # earlier versions stored a subcommand-shaped token that could be a private argument
                if " " in str(r.get("sig", "")):
                    r["sig"] = str(r["sig"]).split(" ", 1)[0]
            atomic_write(self.local / "observations.jsonl",
                         "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows[-MAX_OBS:]))


def clip(text: str) -> str:
    text = SECRET.sub(lambda m: (m[1] + "[redacted]") if m[1] else "[redacted]", text)
    return text if len(text) <= LINE_CAP else text[:LINE_CAP] + "..."


class Digest:
    """Streaming statistics and the bounded line sets a summary needs."""

    def __init__(self):
        self.lines = self.bytes = self.signal_count = self.progress = 0
        self.head: list[str] = []
        self.tail = collections.deque(maxlen=TAIL)
        self.signal: list[tuple[int, str]] = []
        self.groups: "collections.OrderedDict[str, list]" = collections.OrderedDict()

    def add(self, raw: bytes) -> None:
        text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        self.lines += 1
        self.bytes += len(raw)
        if len(self.head) < HEAD:
            self.head.append(text)
        self.tail.append((self.lines, text))
        if "\r" in text or re.search(r"\d+%", text):
            self.progress += 1
        if SIGNAL.search(text):
            self.signal_count += 1
            if len(self.signal) < 400:
                self.signal.append((self.lines, text))
        key = re.sub(r"\d+", "#", text.strip())[:200]
        if key in self.groups:
            self.groups[key][0] += 1
        elif len(self.groups) < 5000:
            self.groups[key] = [1, text, self.lines]

    @property
    def dup_ratio(self) -> float:
        return round(1 - len(self.groups) / self.lines, 3) if self.lines else 0.0

    def summary(self, profile: str, failed: bool, tail: int, max_signal: int) -> str:
        out: list[str] = []
        shown: set[int] = set()

        def put(number: int, text: str) -> None:
            if number not in shown:
                shown.add(number)
                out.append(f"{number}: {clip(text)}")

        for number, text in enumerate(self.head, 1):
            put(number, text)
        if profile == "dedupe":
            repeated = sorted((g for g in self.groups.values() if g[0] >= 3), key=lambda g: -g[0])[:10]
            for count, text, number in sorted(repeated, key=lambda g: g[2]):
                out.append(f"{number}: {clip(text)}  [x{count} similar lines collapsed]")
                shown.add(number)
        if profile in ("signal", "dedupe") or (failed and profile == "tail"):
            limit = max_signal if profile != "tail" else 15
            picked = self.signal[:limit]
            for number, text in picked:
                put(number, text)
            if self.signal_count > len(picked):
                out.append(f"... {self.signal_count - len(picked)} more signal lines in the log")
        for number, text in list(self.tail)[-tail:]:
            put(number, text)
        text = "\n".join(out)
        return text if len(text) <= SUMMARY_CAP else text[:SUMMARY_CAP] + "\n... summary truncated; see the log"


class Result:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def execute(store: Store, argv: list[str], *, profile: str = "signal", tail: int = TAIL,
            max_signal: int = MAX_SIGNAL, raw: bool = False, wrapper: str | None = None,
            noisy_lines: int = NOISY_LINES, cwd: Path | None = None, emit=None) -> Result:
    emit = emit or (lambda s: print(s, flush=True))
    exe = shutil.which(argv[0]) or argv[0]
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")
    log_path = store.local / "logs" / f"{stamp}-{secrets.token_hex(3)}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    digest, held, started = Digest(), [], time.time()
    streaming = raw
    try:
        proc = subprocess.Popen([exe, *argv[1:]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=cwd)
    except OSError as exc:
        emit(f"[digest] cannot start command: {type(exc).__name__}")
        return Result(code=127, log=None, summary="", noisy=False, digest=digest, sig=label(argv), ident=store.identity(argv, cwd))
    with open(log_path, "wb") as log:
        for chunk in iter(proc.stdout.readline, b""):
            log.write(chunk)
            digest.add(chunk)
            if streaming:
                emit(chunk.decode("utf-8", errors="replace").rstrip("\r\n"))
            elif digest.lines > noisy_lines or digest.bytes > NOISY_BYTES:
                held = None
            elif held is not None:
                held.append(chunk)
    code = proc.wait()
    if code < 0 and os.name != "nt":
        code = 128 - code
    noisy = digest.lines > noisy_lines or digest.bytes > NOISY_BYTES
    summary = ""
    if raw:
        pass
    elif not noisy:
        for chunk in held or []:
            emit(chunk.decode("utf-8", errors="replace").rstrip("\r\n"))
    else:
        summary = digest.summary(profile, code != 0, tail, max_signal)
        emit(f"[digest] exit={code} lines={digest.lines} bytes={digest.bytes} profile={profile}"
             + (f" wrapper={wrapper}" if wrapper else "") + f"\nlog: {log_path}\n--- summary ---\n{summary}\n"
             "--- end summary --- (full merged stdout/stderr is in the log; `run --raw -- <argv>` bypasses summarizing)")
    if not noisy:
        log_path.unlink(missing_ok=True)
    sig = label(argv)
    ident = store.identity(argv, cwd)
    store.observe({"t": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "sig": sig, "ah": ident,
                   "exit": code, "lines": digest.lines, "bytes": digest.bytes, "sigl": digest.signal_count,
                   "dup": digest.dup_ratio, "prog": digest.progress, "noisy": noisy, "wrapper": wrapper,
                   "dur": round(time.time() - started, 2)})
    store.prune()
    return Result(code=code, log=str(log_path) if noisy else None, summary=summary, noisy=noisy,
                  digest=digest, sig=sig, ident=ident, log_bytes=digest.bytes)


def noisy_runs(store: Store, ident: str, exit_code: int | None = None) -> list[dict]:
    """Noisy, unwrapped observations of this exact argv in this working directory (optionally with one exit status)."""
    return [r for r in store.observations() if r.get("ah") == ident and r.get("noisy") and not r.get("wrapper")
            and (exit_code is None or r.get("exit") == exit_code)]


def choose_profile(rows: list[dict]) -> tuple[str, dict]:
    median = lambda key: sorted(r.get(key, 0) for r in rows)[len(rows) // 2]
    if median("dup") >= 0.5:
        return "dedupe", {"tail": 20, "max_signal": 25}
    if max(r.get("sigl", 0) for r in rows) > 0:
        return "signal", {"tail": 20, "max_signal": 30}
    return "tail", {"tail": 40, "max_signal": 15}


def wrapper_cwd(store: Store, entry: dict) -> Path:
    return store.root / entry.get("cwd", ".")


def registered_identities(store: Store) -> set[str]:
    return {store.identity(w["argv"], wrapper_cwd(store, w)) for w in store.registry()["wrappers"].values()
            if isinstance(w.get("argv"), list)}


def candidates(store: Store) -> dict[str, int]:
    """Exact commands (not shapes) that were noisy repeatedly and have no wrapper; keys carry no argument text."""
    registered = registered_identities(store)
    noisy = [r for r in store.observations() if r.get("noisy") and not r.get("wrapper") and r.get("ah")]
    counts = collections.Counter((str(r.get("sig", "command")).split(" ", 1)[0], r["ah"]) for r in noisy)
    return {f"{exe}#{ident[:8]}": n for (exe, ident), n in counts.items()
            if n >= MIN_NOISY_RUNS and ident not in registered}


def find_wrapper(store: Store, argv: list[str]):
    here = rel_cwd(store.root, Path.cwd())
    for name, entry in store.registry()["wrappers"].items():
        if entry.get("argv") == argv and entry.get("verified") and entry.get("cwd", ".") == here:
            return name, entry
    return None, None


def cmd_run(store: Store, args) -> int:
    argv = args.argv
    name, entry = find_wrapper(store, argv) if not args.raw else (None, None)
    opts = {"profile": args.profile or (entry or {}).get("profile", "signal")}
    if entry:
        opts.update(tail=entry.get("tail", TAIL), max_signal=entry.get("max_signal", MAX_SIGNAL))
    result = execute(store, argv, raw=args.raw, wrapper=name, noisy_lines=args.threshold_lines, **opts)
    if result.noisy and not args.raw and not name and result.ident not in registered_identities(store):
        count = len(noisy_runs(store, result.ident))
        if count >= MIN_NOISY_RUNS:
            print(f"[digest] candidate: this exact command was noisy {count} times in this directory with no wrapper. "
                  f"If rerunning it is safe and its arguments hold no secrets, create one now from the same directory: "
                  f"digest.py scaffold --name <short-name> -- <same argv>, then digest.py verify <short-name>.")
    return result.code


def secret_args(argv: list[str]) -> list[str]:
    return [a for a in argv[1:] if ARG_SECRET.search(a) or re.fullmatch(r"[A-Za-z0-9+/_\-]{32,}", a)]


def cmd_scaffold(store: Store, args) -> int:
    if not NAME.match(args.name):
        print("wrapper name must match [a-z0-9][a-z0-9-]{0,39}", file=sys.stderr)
        return 2
    if secret_args(args.argv):
        print("refused: arguments look like they contain a secret; wrappers store argv in a tracked file", file=sys.stderr)
        return 2
    here = rel_cwd(store.root, Path.cwd())
    if here is None:
        print("refused: wrappers must be created from inside the project (their working directory is stored relative to it)",
              file=sys.stderr)
        return 2
    ident = store.identity(args.argv)
    expected = 0 if args.expect_exit is None else args.expect_exit
    rows = noisy_runs(store, ident, expected)
    if len(rows) < args.min_noisy:
        print(f"refused: this exact command in this directory has {len(rows)} noisy observations ending with exit "
              f"{expected} (need {args.min_noisy}); quiet, one-off or differently behaving commands get no wrapper. "
              f"A command that is expected to exit nonzero needs --expect-exit N", file=sys.stderr)
        return 3
    data = store.registry()
    if args.name in data["wrappers"]:
        print(f"refused: wrapper '{args.name}' already exists", file=sys.stderr)
        return 3
    profile, params = choose_profile(rows)
    entry = {"argv": args.argv, "sig": label(args.argv), "profile": profile, **params, "verified": False,
             "expect_exit": expected,
             "basis": {"noisy_runs": len(rows), "median_lines": sorted(r["lines"] for r in rows)[len(rows) // 2]}}
    if here != ".":
        entry["cwd"] = here
    data["wrappers"][args.name] = entry
    store.save_registry(data)
    print(f"scaffolded '{args.name}' (profile={profile}, expect_exit={expected}) in {REGISTRY}; "
          f"run `digest.py verify {args.name}` to enable it")
    return 0


def cmd_verify(store: Store, args) -> int:
    data = store.registry()
    entry = data["wrappers"].get(args.name)
    if not entry:
        print(f"no wrapper named '{args.name}'", file=sys.stderr)
        return 2
    captured: list[str] = []
    result = execute(store, entry["argv"], profile=entry["profile"], tail=entry["tail"], max_signal=entry["max_signal"],
                     wrapper=args.name, cwd=wrapper_cwd(store, entry), emit=captured.append)
    problems = []
    expected = entry.get("expect_exit", 0)
    if result.code != expected:
        problems.append(f"exit status {result.code} differs from the expected {expected}")
    if not result.noisy:
        problems.append("the run was not noisy, so the wrapper has nothing to summarize")
    else:
        log = Path(result.log)
        if not log.is_file() or log.stat().st_size != result.log_bytes:
            problems.append("log is missing or incomplete")
        if len(result.summary) >= result.log_bytes:
            problems.append("summary is not smaller than the output")
        if len(result.summary) > SUMMARY_CAP + 80:
            problems.append("summary exceeds its bound")
        if result.code != 0 and not result.digest.signal_count and not result.summary:
            problems.append("failing run produced no summary")
    if result.code == 127:
        problems.append("command could not start")
    if problems:
        print("verification failed: " + "; ".join(problems), file=sys.stderr)
        return 4
    entry.update(verified=True, verified_exit=result.code, verified_noisy=True)
    store.save_registry(data)
    print(f"verified '{args.name}': exit={result.code} noisy={result.noisy}; later `run -- <argv>` or `wrap {args.name}` uses it")
    return 0


def cmd_wrap(store: Store, args) -> int:
    entry = store.registry()["wrappers"].get(args.name)
    if not entry or not entry.get("verified"):
        print(f"wrapper '{args.name}' is missing or unverified; use `run -- <argv>` or `verify`", file=sys.stderr)
        return 2
    return execute(store, entry["argv"] + args.extra, profile=entry["profile"], tail=entry["tail"],
                   max_signal=entry["max_signal"], wrapper=args.name, cwd=wrapper_cwd(store, entry)).code


def cmd_list(store: Store, args) -> int:
    print(json.dumps({"wrappers": {n: {k: e.get(k) for k in ("sig", "profile", "verified")} for n, e in store.registry()["wrappers"].items()},
                      "candidates": candidates(store)}, indent=2, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None, help="project root (default: enclosing git root or cwd)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="run an exact argv, summarizing only noisy output")
    p.add_argument("--raw", action="store_true", help="stream output unchanged (still logged and observed)")
    p.add_argument("--profile", choices=PROFILES)
    p.add_argument("--threshold-lines", type=int, default=NOISY_LINES)
    p.add_argument("argv", nargs=argparse.REMAINDER)
    p = sub.add_parser("scaffold", help="register a candidate wrapper from observations")
    p.add_argument("--name", required=True)
    p.add_argument("--min-noisy", type=int, default=MIN_NOISY_RUNS)
    p.add_argument("--expect-exit", type=int, default=None, help="declare an expected nonzero exit status (default 0)")
    p.add_argument("argv", nargs=argparse.REMAINDER)
    sub.add_parser("verify").add_argument("name")
    p = sub.add_parser("wrap")
    p.add_argument("name")
    p.add_argument("extra", nargs=argparse.REMAINDER)
    sub.add_parser("list", help="wrappers and candidate command shapes")
    sub.add_parser("candidates", help="alias of list")
    sub.add_parser("prune", help="apply log/observation retention now")
    args = parser.parse_args(argv)
    store = Store((args.root or find_root(Path.cwd())).resolve())
    if args.cmd in ("run", "scaffold"):
        args.argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        if not args.argv:
            parser.error("a command is required after --")
    if args.cmd == "wrap":
        args.extra = args.extra[1:] if args.extra[:1] == ["--"] else args.extra
    if args.cmd == "prune":
        store.prune()
        return 0
    return {"run": cmd_run, "scaffold": cmd_scaffold, "verify": cmd_verify, "wrap": cmd_wrap,
            "list": cmd_list, "candidates": cmd_list}[args.cmd](store, args)


if __name__ == "__main__":
    raise SystemExit(main())
