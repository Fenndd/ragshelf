"""One-time, per-machine setup for the usage guard's reader (Windows; run it once, with the user's consent).

  python .claude/hooks/setup_usage_reader.py [--expect-tz <IANA zone>] [--probe-dir <folder>] [--dry-run]

It creates the user-level home (default %LOCALAPPDATA%\\agent-usage, override with AGENT_USAGE_HOME or --home) with a
private venv (pywinpty, pyte, wcwidth, tzdata), a probe folder and `config.json`, then takes one live `/usage` reading to prove the
chain works. It never edits `~/.claude.json` and never accepts a trust dialog: if the Claude CLI does not yet trust the
probe folder, it prints the one manual step and stops. The reading uses no model prompt. Safe to re-run: existing parts
are kept. Pass `--probe-dir` to reuse a folder the CLI already trusts.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # importing the sibling guard must not leave __pycache__ in the project
sys.path.insert(0, str(HERE))
import usage_guard as ug  # noqa: E402

PINS = ["pywinpty==3.1.2", "pyte==0.8.2", "wcwidth==0.9.6", "tzdata==2026.6"]  # wcwidth is pyte's dependency; versions checked 2026-12-03/04
TRUST_REFUSALS = ("trust_prompt", "startup_dialog", "input_not_ready", "timeout_startup")


def manual_trust_steps(probe):
    return (f"The Claude CLI does not accept the probe folder yet (a trust or startup dialog is shown there).\n"
            f"One-time manual step (this setup never edits ~/.claude.json or answers the dialog for you):\n"
            f"  1. Open a terminal and run:  cd \"{probe}\" ; claude\n"
            f"  2. Answer the folder-trust question with yes (and dismiss any first-run notice), then type /exit.\n"
            f"  3. Re-run this setup. Add --probe-dir \"{probe}\" if you chose a custom folder.")


def run(cmd, runner=subprocess.run):
    return runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def reader_json(proc):
    for line in reversed((proc.stdout or "").splitlines()):
        try:
            data = json.loads(line)
            if isinstance(data, dict):
                return data
        except ValueError:
            continue
    return {"ok": False, "refused": f"no_output(exit {proc.returncode})"}


def setup(args, runner=subprocess.run, out=print, windows=None):
    windows = (os.name == "nt") if windows is None else windows
    if not windows:
        out("The usage reader is Windows-only; the hook stays silent here. Nothing to set up.")
        return 0
    home = Path(args.home or ug.agent_home())
    probe = Path(args.probe_dir) if args.probe_dir else home / "probe"
    py = Path(ug.venv_python(str(home)))
    exe = args.exe or shutil.which("claude")
    plan = [f"home: {home}", f"venv: {py.parent.parent} ({'present' if py.is_file() else 'will be created'}; pip: {', '.join(PINS)})",
            f"probe folder: {probe} ({'present' if probe.is_dir() else 'will be created'})",
            f"claude CLI: {exe or 'NOT FOUND on PATH (pass --exe)'}", f"expected timezone: {args.expect_tz or 'detect from the first reading'}"]
    out("\n".join(plan))
    if args.dry_run:
        out("Dry run: nothing was changed.")
        return 0
    if not exe:
        out("Cannot continue: claude CLI not found. Install it or pass --exe <path to claude.exe>.")
        return 2
    home.mkdir(parents=True, exist_ok=True)
    probe.mkdir(parents=True, exist_ok=True)
    if not py.is_file():
        out("Creating the venv...")
        if run([sys.executable, "-m", "venv", str(py.parent.parent)], runner).returncode != 0:
            out("venv creation failed.")
            return 2
    if not args.skip_pip:
        out("Installing pinned packages into the venv...")
        done = run([str(py), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", *PINS], runner)
        if done.returncode != 0:
            out("pip install failed:\n" + (done.stderr or done.stdout or "").strip()[-800:])
            return 2
    reader = HERE / "usage_reader.py"
    base = [str(py), "-B", "-I", str(reader), "--home", str(home), "--cwd", str(probe), "--exe", exe]
    tz = args.expect_tz
    if not tz:
        out("Reading /usage once to detect the timezone (about 10 s, no model prompt)...")
        res = reader_json(run(base + ["--detect-tz"], runner))
        if not res.get("ok"):
            return failed(res, probe, out)
        tz = res["tz"]
    cfg_path = home / "config.json"
    cfg = ug.read_json(str(cfg_path)) or {}
    cfg.update({"probe_cwd": str(probe), "expect_tz": tz, "exe": exe})
    ug.atomic_write_json(str(cfg_path), cfg)
    out("Taking the verification reading...")
    res = reader_json(run([str(py), "-B", "-I", str(reader), "--home", str(home)], runner))
    if not res.get("ok"):
        return failed(res, probe, out)
    out(f"OK: {res['pct']:g}% of the current 5-hour window, reading written to {home / 'reading.json'}.\n"
        f"The project hooks in .claude/settings.json now run automatically in every session; nothing else to do.")
    return 0


def failed(res, probe, out):
    reason = res.get("refused", "unknown")
    out(f"Reading refused: {reason}")
    if reason in TRUST_REFUSALS:
        out(manual_trust_steps(probe))
    elif reason == "timezone_mismatch":
        out("The /usage timezone differs from --expect-tz; re-run without --expect-tz to detect it.")
    else:
        out("Fails closed by design. Diagnose with: <home>\\venv\\Scripts\\python.exe -I .claude/hooks/usage_reader.py --echo-only")
    return 2


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--home", help="user-level state folder (default %%LOCALAPPDATA%%\\agent-usage)")
    p.add_argument("--probe-dir", help="an empty folder the Claude CLI already trusts (default <home>\\probe)")
    p.add_argument("--expect-tz", help="IANA zone that /usage prints after the reset time (default: detected)")
    p.add_argument("--exe", help="path to claude.exe (default: found on PATH)")
    p.add_argument("--skip-pip", action="store_true", help="keep the existing venv packages")
    p.add_argument("--dry-run", action="store_true", help="print the plan and change nothing")
    return setup(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
