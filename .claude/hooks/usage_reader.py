"""Detached, read-only `/usage` reader for the usage guard (Windows). Started by usage_guard.py, or by hand for diagnosis.

It takes one fresh reading of the account-wide 5-hour usage from the signed-in native Claude CLI through its interactive
`/usage` command (pywinpty + pyte in the user-level venv) and writes `<home>/reading.json` atomically. Run it with that
venv's python and `-I`:
  <home>\\venv\\Scripts\\python.exe -I usage_reader.py --home <home> [--token <lock token>]
  ... --echo-only   types `/usage`, reports the input rows, never presses Enter (diagnosis after a CLI update)
  ... --detect-tz   one reading that prints the timezone `/usage` shows, writes nothing (used by the setup script)

What it sends to the CLI, and nothing else: the text "/usage" (only after the input box is idle and no trust, login or other
startup dialog is shown), Enter (only after "/usage" is visibly the whole input line), then Escape and Ctrl+C. No `-p`, no
model prompt, no internal endpoint, no window focus; every read is a fresh process whose tree is killed at the end.
The rendered screen (pyte), not the raw byte stream, is parsed. Fails closed: sign-in, trust or startup dialog, missing,
ambiguous or weekly-only "Current session" block, malformed percent or reset, timezone mismatch, a reset more than 5 hours
away, timeout. The raw screen is never printed; a redacted block is kept only with --debug-block.
"""
import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True  # importing the sibling guard must not leave __pycache__ in the project
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I drops the script directory; the sibling guard is explicit
import usage_guard as ug  # noqa: E402

AUTH = re.compile(r"please run /login|select login method|not logged in|invalid api key|oauth token (has )?expired|login required", re.I)
TRUST = re.compile(r"trust (the files|this folder)|do you trust|trust the authors", re.I)
SESSION = re.compile(r"current session", re.I)
WEEK = re.compile(r"\bweek(ly)?\b", re.I)
PCT = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*%\s*used", re.I)
RESET = re.compile(r"resets?\s+(?:at\s+)?(?:(?P<mon>[A-Z][a-z]{2})\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?"
                   r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)\s*\((?P<tz>[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+)*)\)", re.I)
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
WINDOW = 5 * 3600
SAME_WINDOW = 900  # CLI versions round the same reset differently (22:49 vs 22:50): resets within 15 min are one window
# Confirmed in `--help` of CLI 2.1.211 and 2.1.336: no customizations/hooks/MCP, no built-in tools.
ISOLATION = ["--safe-mode", "--strict-mcp-config", "--tools", ""]
# Input row as rendered by 2.1.211 and 2.1.336: prompt glyph at column 0 followed by a NO-BREAK SPACE
# (">\xa0Try ..." idle, ">\xa0/usage" typed). Indented "  > ..." rows are menu selections (a startup dialog such as
# "  > No, start without it", or the autocomplete list "  > /usage   Show ...") and must never count.
PROMPT = re.compile(r"^(?:[│|] ?)?[>❯›]\xa0")
ECHO = re.compile(r"^(?:[│|] ?)?[>❯›]\xa0/usage\s*[│|]?\s*$")
MENU = re.compile(r"^\s+[>❯›] \S")


def clean_env():
    """The caller's env minus every Claude/Anthropic host variable (a Desktop parent sets CLAUDE_CODE_SIMPLE,
    ANTHROPIC_BASE_URL, session ids...), so the child behaves like one started from a normal shell; no auto-update."""
    env = {k: v for k, v in os.environ.items() if not re.match(r"(CLAUDE|ANTHROPIC|CCD_|MCP_)", k, re.I)}
    env["DISABLE_AUTOUPDATER"] = "1"
    return env


def redact(lines):
    return [re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "<email>", l).rstrip() for l in lines if l.strip()]


def input_rows(lines):
    """Only prompt rows and rows mentioning /usage, redacted and ascii-escaped: safe to print for diagnosis."""
    return [ascii(l) for l in redact(lines) if PROMPT.match(l) or "/usage" in l][:8]


class Refused(Exception):
    pass


def parse_screen(lines, expect_tz, now):
    """Rendered screen lines -> (pct, reset_epoch, tz). `expect_tz` None accepts the zone shown. Raises Refused. Pure."""
    text = "\n".join(lines)
    if TRUST.search(text):
        raise Refused("trust_prompt")
    heads = [i for i, l in enumerate(lines) if SESSION.search(l)]
    if not heads:
        raise Refused("weekly_only_or_no_session_block" if WEEK.search(text) else "no_session_block")
    if len(heads) > 1:
        raise Refused("ambiguous_session_block")
    block = []
    for l in lines[heads[0] + 1: heads[0] + 7]:
        if WEEK.search(l) or (l.strip() and SESSION.search(l)):
            break  # the next (weekly) block starts: never read its numbers as the session's
        block.append(l)
    pcts = [m for l in block for m in PCT.findall(l)]
    resets = [m for l in block for m in RESET.finditer(l)]
    if len(pcts) != 1 or len(resets) != 1:
        raise Refused("malformed_session_block")
    pct, r = float(pcts[0]), resets[0]
    if not 0 <= pct <= 100:
        raise Refused("malformed_percent")
    if expect_tz is not None and r["tz"] != expect_tz:
        raise Refused("timezone_mismatch")
    try:
        tz = ZoneInfo(r["tz"])
    except Exception:  # noqa: BLE001 - unknown zone or missing tzdata
        raise Refused("unknown_timezone")
    local_now = datetime.fromtimestamp(now, tz)
    hour = int(r["h"]) % 12 + (12 if r["ap"].lower() == "pm" else 0)
    if not 0 <= int(r["m"] or 0) < 60 or not 1 <= int(r["h"]) <= 12:
        raise Refused("malformed_reset")
    if r["mon"]:
        if r["mon"].title() not in MONTHS:
            raise Refused("malformed_reset")
        try:
            at = lambda year: datetime(year, MONTHS[r["mon"].title()], int(r["day"]), hour, int(r["m"] or 0), tzinfo=tz)
            cand = at(local_now.year)
            if cand.timestamp() <= now:  # month and day already passed this year: the next year (Dec 31 -> Jan 1)
                cand = at(local_now.year + 1)
        except ValueError:  # impossible date such as Feb 30
            raise Refused("malformed_reset")
    else:
        cand = local_now.replace(hour=hour, minute=int(r["m"] or 0), second=0, microsecond=0)
        if cand.timestamp() <= now:
            cand += timedelta(days=1)
    reset = cand.timestamp()
    if not 0 < reset - now <= WINDOW + 120:
        raise Refused("reset_outside_5h_window")
    return pct, reset, r["tz"]


def settle_until(settle, done, quiet, end, deadline, clock=time.monotonic):
    """Call `settle(quiet, stop)` until `done()` or the earlier of `end` and `deadline`; never loops past the deadline
    (settle returns at once then, which would spin)."""
    stop = min(end, deadline)
    while clock() < stop and not done():
        settle(quiet, stop)


def read_usage(cwd, expect_tz, exe=None, timeout=60.0, cols=120, rows=50, echo_only=False, isolate=True):
    import pyte
    from winpty import PtyProcess
    exe = exe or shutil.which("claude")
    if not exe:
        raise Refused("cli_not_found")
    screen = pyte.Screen(cols, rows)
    stream, q, sent, prompt_ok = pyte.Stream(screen), queue.Queue(), [], []
    proc = PtyProcess.spawn([exe, *(ISOLATION if isolate else [])], cwd=cwd, env=clean_env(), dimensions=(rows, cols))
    pid, deadline = proc.pid, time.monotonic() + timeout

    def pump():
        while True:
            try:
                q.put(proc.read(4096))
            except Exception:
                q.put(None)
                return
    threading.Thread(target=pump, daemon=True).start()

    def settle(quiet, until):
        last = time.monotonic()
        while time.monotonic() < min(until, deadline):
            try:
                chunk = q.get(timeout=0.2)
            except queue.Empty:
                if time.monotonic() - last >= quiet:
                    return True
                continue
            if chunk is None:
                raise Refused("cli_exited")
            stream.feed(chunk)
            last = time.monotonic()
        return False

    def send(s):
        sent.append({"/usage": "text:/usage", "\r": "enter", "\x1b": "escape", "\x03": "ctrl-c"}[s])
        proc.write(s)

    try:
        if not settle(2.5, time.monotonic() + 30):
            raise Refused("timeout_startup")
        text = "\n".join(screen.display)
        if TRUST.search(text):
            raise Refused("trust_prompt")
        if AUTH.search(text):
            raise Refused("auth")
        before = input_rows(screen.display)
        if any(MENU.match(l) for l in screen.display):
            raise Refused("startup_dialog")  # never type or press keys into a dialog
        if sum(bool(PROMPT.match(l)) for l in screen.display) != 1:
            raise Refused("input_not_ready")
        prompt_ok.append(True)
        send("/usage")
        settle_until(settle, lambda: any(ECHO.match(l) for l in screen.display), 0.5, time.monotonic() + 5, deadline)
        if echo_only:
            return {"echoed": any(ECHO.match(l) for l in screen.display), "before": before,
                    "rows": input_rows(screen.display)}, sent
        if not any(ECHO.match(l) for l in screen.display):
            raise Refused("command_not_echoed")  # never press Enter on anything else
        send("\r")
        end = min(time.monotonic() + 25, deadline)
        panel = lambda: bool(SESSION.search("\n".join(screen.display)) and PCT.search("\n".join(screen.display)))
        settle_until(settle, panel, 1.5, end, deadline)
        if panel():
            settle(1.0, end)  # let the panel finish rendering
        lines = list(screen.display)
        if AUTH.search("\n".join(lines)) and not SESSION.search("\n".join(lines)):
            raise Refused("auth")
        try:
            pct, reset, tz = parse_screen(lines, expect_tz, time.time())
        except Refused as e:
            e.block = redact(lines)
            raise
        return {"pct": pct, "resets_at": reset, "tz": tz}, sent
    except Refused as e:
        if not getattr(e, "block", None):
            e.block = redact(screen.display)
        e.rows = input_rows(screen.display)
        raise
    finally:
        for key in ("\x1b", "\x03", "\x03") if prompt_ok else ():  # no keys at all unless the input row was confirmed
            try:
                send(key)
                time.sleep(0.4)
            except Exception:
                break
        try:
            proc.terminate(force=True)
        except Exception:
            pass
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, creationflags=0x08000000)


def canonical_window(prev, reset, now):
    """(resets_at, window) of the current window; an existing window whose reset lies within 15 minutes is reused."""
    if prev and prev["resets_at"] > now and abs(prev["resets_at"] - reset) <= SAME_WINDOW:
        return prev["resets_at"], prev["window"]
    return int(reset), f"5h-{int(reset)}"


def record_attempt(home, now, ok, refused=None):
    prev = ug.read_json(os.path.join(home, "last_attempt.json")) or {}
    fails = 0 if ok else (prev.get("fails", 0) if isinstance(prev.get("fails"), int) else 0) + 1
    data = {"at": now, "ok": ok, "fails": fails}
    if refused:
        data["refused"] = refused
    ug.atomic_write_json(os.path.join(home, "last_attempt.json"), data)


def collect(home, cwd=None, expect_tz=None, exe=None, timeout=60.0, reader=None, clock=time.time):
    """One reading using the user-level config, written to `<home>/reading.json`. Returns the reading; raises Refused."""
    reader = reader or read_usage
    cfg = ug.read_json(os.path.join(home, "config.json")) or {}
    cwd, tz, exe = cwd or cfg.get("probe_cwd"), expect_tz or cfg.get("expect_tz"), exe or cfg.get("exe")
    try:
        if not cwd or not tz:
            raise Refused("not_configured")
        r, _ = reader(cwd, tz, exe, timeout)
        now = clock()
        resets_at, window = canonical_window(ug.read_reading(home), r["resets_at"], now)
        reading = {"pct": r["pct"], "resets_at": resets_at, "window": window, "read_at": int(now), "source": "cli-usage"}
        ug.atomic_write_json(os.path.join(home, "reading.json"), reading)
        record_attempt(home, now, True)
        return reading
    except Refused as e:
        record_attempt(home, clock(), False, str(e))
        raise


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--home", default=ug.agent_home())
    a.add_argument("--token", help="lock token from the guard; the lock is released on exit")
    a.add_argument("--cwd")
    a.add_argument("--expect-tz")
    a.add_argument("--exe")
    a.add_argument("--timeout", type=float, default=60.0)
    a.add_argument("--echo-only", action="store_true", help="type /usage, report the input rows, never press Enter")
    a.add_argument("--detect-tz", action="store_true", help="print the timezone /usage shows; write nothing")
    a.add_argument("--no-isolation", action="store_true", help="diagnosis only, requires --echo-only")
    a.add_argument("--debug-block", help="on refusal, write the redacted screen lines to this file (never printed)")
    a = a.parse_args(argv)
    if a.no_isolation and not a.echo_only:
        sys.exit("--no-isolation is only allowed with --echo-only")
    t0, out = time.time(), None
    try:
        cfg = ug.read_json(os.path.join(a.home, "config.json")) or {}
        cwd, exe = a.cwd or cfg.get("probe_cwd"), a.exe or cfg.get("exe")
        if a.echo_only or a.detect_tz:
            if not cwd or (a.echo_only and not (a.expect_tz or cfg.get("expect_tz"))):
                raise Refused("not_configured")
            if a.echo_only:
                r, sent = read_usage(cwd, a.expect_tz or cfg.get("expect_tz"), exe, a.timeout, echo_only=True,
                                     isolate=not a.no_isolation)
                out = {"echo_only": True, **r, "sent": sent}
            else:
                r, sent = read_usage(cwd, a.expect_tz, exe, a.timeout)  # None: accept the zone the CLI shows
                out = {"ok": True, "tz": r["tz"], "pct": r["pct"], "resets_at": int(r["resets_at"]), "sent": sent}
        else:
            reading = collect(a.home, a.cwd, a.expect_tz, a.exe, a.timeout)
            out = {"ok": True, **reading, "seconds": round(time.time() - t0, 1)}
    except Refused as e:
        out = {"ok": False, "refused": str(e), "seconds": round(time.time() - t0, 1), "input_rows": getattr(e, "rows", [])}
        if a.debug_block and getattr(e, "block", None):
            with open(a.debug_block, "w", encoding="utf-8") as f:
                f.write("\n".join(e.block))
    except Exception as e:  # noqa: BLE001 - keep a clean machine-readable result for the setup script
        out = {"ok": False, "refused": f"error:{type(e).__name__}"}
        if not (a.echo_only or a.detect_tz):
            try:
                record_attempt(a.home, time.time(), False, out["refused"])
            except Exception:  # noqa: BLE001
                pass
    finally:
        if a.token:
            ug.release_lock(a.home, a.token)
    print(json.dumps(out))
    return 0 if out.get("ok") or out.get("echoed") else 2


if __name__ == "__main__":
    sys.exit(main())
