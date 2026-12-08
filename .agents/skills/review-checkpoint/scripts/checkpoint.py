#!/usr/bin/env python3
"""Review checkpoints: per reviewer and unit results, stale detection, resume, compact report (stdlib only).

Layout under <root>/.agent-local/reviews/<id>/ (local, gitignored):
  scope.json                      reviewers, units (path lists) and evidence paths, fixed at init
  results/<reviewer>__<unit>.json one file per reviewer/unit, written atomically by that reviewer only
  verifications/<finding>.json    independent verifier verdict for one finding

A result is current only while its recorded source identity (content hash of the
unit's files plus the evidence files) equals the identity computed now; otherwise
it is stale and that pair must be redone. Partial results list what is unreviewed
and are resumed, not repeated. Aggregation happens on read, so parallel reviewers
never share a file.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

BASE = ".agent-local/reviews"
SKIP_DIRS = {".git", ".agent-local", "node_modules", "__pycache__"}
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_REASON, MAX_FINDINGS_SHOWN, MAX_TODO_SHOWN = 300, 25, 40


def fail(message: str, code: int = 2):
    print(message, file=sys.stderr)
    raise SystemExit(code)


def find_root(start: Path) -> Path:
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return start


def atomic_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class Review:
    def __init__(self, root: Path, review_id: str):
        if not ID.match(review_id):
            fail("review id must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}")
        self.root, self.id = root, review_id
        self.dir = root / BASE / review_id

    def scope(self) -> dict:
        scope = read_json(self.dir / "scope.json")
        if not isinstance(scope, dict):
            fail(f"no review '{self.id}'; run init first")
        return scope

    def files(self, paths: list[str]) -> list[str]:
        found: set[str] = set()
        for item in paths:
            target = (self.root / item).resolve()
            try:
                target.relative_to(self.root.resolve())
            except ValueError:
                fail(f"path outside the project root: {item}")
            if target.is_dir():
                for current, dirs, names in os.walk(target):
                    dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                    found.update(Path(current, n).relative_to(self.root.resolve()).as_posix() for n in names)
            else:
                found.add(target.relative_to(self.root.resolve()).as_posix())
        return sorted(found)

    def digest(self, paths: list[str]) -> str:
        h = hashlib.sha256()
        for rel in paths:
            path = self.root / rel
            try:
                content = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                content = "absent"
            h.update(f"{rel}\0{content}\n".encode())
        return h.hexdigest()[:16]

    def identity(self, scope: dict, unit: str) -> str:
        unit_files = self.files(scope["units"][unit])
        evidence = self.files(scope.get("evidence", []))
        return hashlib.sha256((self.digest(unit_files) + self.digest(evidence)).encode()).hexdigest()[:16]

    def result_path(self, reviewer: str, unit: str) -> Path:
        return self.dir / "results" / f"{reviewer}__{unit}.json"

    def pairs(self, scope: dict):
        return [(r, u) for r in scope["reviewers"] for u in scope["units"]]

    def states(self, scope: dict) -> list[dict]:
        rows = []
        for reviewer, unit in self.pairs(scope):
            current = self.identity(scope, unit)
            path = self.result_path(reviewer, unit)
            row = {"reviewer": reviewer, "unit": unit}
            if not path.exists():
                row.update(state="missing", action="review")
            else:
                data = read_json(path)
                if not isinstance(data, dict) or data.get("status") not in ("complete", "partial"):
                    row.update(state="invalid", action="redo")
                elif data.get("identity") != current:
                    row.update(state="stale", action="redo")
                elif data["status"] == "partial":
                    row.update(state="partial", action="resume", remaining=data.get("coverage", {}).get("remaining", []), data=data)
                else:
                    row.update(state="complete", data=data)
            rows.append(row)
        return rows


def cmd_init(rev: Review, args) -> int:
    units = {}
    for spec in args.unit:
        name, sep, paths = spec.partition("=")
        if not sep or not ID.match(name) or not paths:
            fail(f"unit must be name=path[,path...]: {spec}")
        units[name] = sorted(p for p in paths.split(",") if p)
    for reviewer in args.reviewer:
        if not ID.match(reviewer):
            fail(f"invalid reviewer name: {reviewer}")
    scope = {"id": rev.id, "reviewers": sorted(set(args.reviewer)), "units": units, "evidence": sorted(args.evidence)}
    existing = read_json(rev.dir / "scope.json")
    if existing:
        same = all(existing.get(k) == scope[k] for k in ("reviewers", "units", "evidence"))
        if not same and not args.reset:
            fail("scope differs from the existing review; use a new id or --reset to discard its results", 3)
        if not same:
            for folder in ("results", "verifications"):
                for stale in (rev.dir / folder).glob("*.json"):
                    stale.unlink()
    for unit in units:
        rev.files(units[unit])
    scope["created"] = (existing or {}).get("created") or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    atomic_write(rev.dir / "scope.json", scope)
    print(f"review '{rev.id}': {len(scope['reviewers'])} reviewer(s) x {len(units)} unit(s)")
    return 0


def cmd_identity(rev: Review, args) -> int:
    scope = rev.scope()
    if args.unit not in scope["units"]:
        fail(f"unknown unit: {args.unit}")
    print(rev.identity(scope, args.unit))
    return 0


def finding_id(reviewer: str, unit: str, f: dict) -> str:
    return hashlib.sha1(f"{reviewer}|{unit}|{f['file']}|{f['line']}|{f['reason']}".encode()).hexdigest()[:10]


def cmd_submit(rev: Review, args) -> int:
    scope = rev.scope()
    if args.reviewer not in scope["reviewers"] or args.unit not in scope["units"]:
        fail("reviewer or unit is not part of this review's scope")
    try:
        raw = json.loads(sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        fail(f"cannot read result JSON: {type(exc).__name__}")
    if not isinstance(raw, dict) or raw.get("status") not in ("complete", "partial"):
        fail("result needs status 'complete' or 'partial'")
    unit_files = rev.files(scope["units"][args.unit])
    covered = raw.get("coverage", {}).get("reviewed", [])
    reviewed = set(unit_files) if covered == "all" else {Path(p).as_posix() for p in covered if isinstance(p, str)}
    current = rev.identity(scope, args.unit)
    path = rev.result_path(args.reviewer, args.unit)
    prior = read_json(path)
    if isinstance(prior, dict) and prior.get("identity") == args.identity:
        reviewed |= set(prior.get("coverage", {}).get("reviewed", []))
        carried = {f["id"]: f for f in prior.get("findings", []) if isinstance(f, dict) and "id" in f}
    else:
        carried = {}
    findings = dict(carried)
    for f in raw.get("findings", []):
        if not isinstance(f, dict) or not isinstance(f.get("file"), str) or not isinstance(f.get("line"), int) or not isinstance(f.get("reason"), str):
            fail("each finding needs string file, integer line and string reason")
        item = {"file": f["file"], "line": f["line"], "reason": f["reason"][:MAX_REASON],
                "severity": str(f.get("severity", "unspecified"))[:20]}
        item["id"] = finding_id(args.reviewer, args.unit, item)
        findings[item["id"]] = item
    remaining = sorted(set(unit_files) - reviewed)
    if raw["status"] == "complete" and remaining:
        fail(f"claimed complete but {len(remaining)} unit file(s) are not in coverage.reviewed: {', '.join(remaining[:5])}", 3)
    status = "complete" if not remaining else "partial"
    if args.identity != current:
        fail("source identity changed since this review started; the result would be stale. Re-read the unit and redo it", 4)
    data = {"reviewer": args.reviewer, "unit": args.unit, "status": status, "identity": args.identity,
            "submitted": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "findings": sorted(findings.values(), key=lambda x: (x["file"], x["line"])),
            "coverage": {"reviewed": sorted(reviewed & set(unit_files)), "remaining": remaining},
            "artifact": raw.get("artifact")}
    atomic_write(path, data)
    print(f"recorded {args.reviewer}/{args.unit}: {status}, {len(data['findings'])} finding(s), {len(remaining)} file(s) remaining")
    return 0


def todo(rows: list[dict]) -> list[dict]:
    return [{k: r[k] for k in ("reviewer", "unit", "action", "state", "remaining") if k in r}
            for r in rows if r["state"] != "complete"]


def cmd_status(rev: Review, args) -> int:
    rows = rev.states(rev.scope())
    print(json.dumps({"id": rev.id, "pairs": [{k: v for k, v in r.items() if k not in ("data", "remaining")} for r in rows],
                      "todo": todo(rows)[:MAX_TODO_SHOWN]}, indent=2))
    return 0


def cmd_verify(rev: Review, args) -> int:
    scope = rev.scope()
    owner = identity = None
    for r in rev.states(scope):
        for f in r.get("data", {}).get("findings", []):
            if f["id"] == args.finding:
                owner, identity = r["reviewer"], r["data"]["identity"]
    if owner is None:
        fail("no current finding with that id")
    if owner == args.by:
        fail("a finding cannot be verified by the reviewer who raised it", 3)
    atomic_write(rev.dir / "verifications" / f"{args.finding}.json",
                 {"finding": args.finding, "identity": identity, "verdict": args.verdict, "by": args.by, "note": (args.note or "")[:MAX_REASON]})
    print(f"finding {args.finding}: {args.verdict}")
    return 0


def cmd_report(rev: Review, args) -> int:
    scope = rev.scope()
    rows = rev.states(scope)
    open_items = todo(rows)
    findings, rejected, artifacts = [], 0, []
    for r in rows:
        data = r.get("data") or {}
        if r["state"] in ("complete", "partial") and data.get("artifact"):
            artifacts.append(data["artifact"])
        for f in data.get("findings", []) if r["state"] in ("complete", "partial") else []:
            v = read_json(rev.dir / "verifications" / f"{f['id']}.json")
            current = isinstance(v, dict) and v.get("identity") == data.get("identity")
            verdict = v["verdict"] if current else "unverified"  # a verdict on older sources is stale
            if verdict == "rejected":
                rejected += 1
                continue
            findings.append({"id": f["id"], "verdict": verdict, "severity": f["severity"], "evidence": f"{f['file']}:{f['line']}",
                             "reason": f["reason"], "reviewer": r["reviewer"], "unit": r["unit"]})
    verdict = "incomplete" if open_items else ("findings" if findings else "no-findings")
    complete = sum(1 for r in rows if r["state"] == "complete")
    print(json.dumps({"id": rev.id, "verdict": verdict, "coverage": {"complete": complete, "total": len(rows)},
                      "remaining": open_items[:MAX_TODO_SHOWN], "findings": findings[:MAX_FINDINGS_SHOWN],
                      "findings_omitted": max(0, len(findings) - MAX_FINDINGS_SHOWN), "rejected": rejected,
                      "needs_independent_verification": [f["id"] for f in findings if f["verdict"] == "unverified"][:MAX_FINDINGS_SHOWN],
                      "artifacts": sorted(set(artifacts))[:MAX_FINDINGS_SHOWN]}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("id")
    p.add_argument("--reviewer", action="append", required=True)
    p.add_argument("--unit", action="append", required=True, help="name=path[,path...]")
    p.add_argument("--evidence", action="append", default=[], help="requirement/spec path that also invalidates results")
    p.add_argument("--reset", action="store_true")
    p = sub.add_parser("identity")
    p.add_argument("id")
    p.add_argument("unit")
    p = sub.add_parser("submit")
    p.add_argument("id")
    p.add_argument("--reviewer", required=True)
    p.add_argument("--unit", required=True)
    p.add_argument("--identity", required=True, help="value printed by `identity` when the review of this unit began")
    p.add_argument("--file", default="-")
    sub.add_parser("status").add_argument("id")
    p = sub.add_parser("verify")
    p.add_argument("id")
    p.add_argument("--finding", required=True)
    p.add_argument("--verdict", choices=("confirmed", "rejected"), required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--note")
    sub.add_parser("report").add_argument("id")
    args = parser.parse_args(argv)
    rev = Review((args.root or find_root(Path.cwd())).resolve(), args.id)
    return {"init": cmd_init, "identity": cmd_identity, "submit": cmd_submit, "status": cmd_status,
            "verify": cmd_verify, "report": cmd_report}[args.cmd](rev, args)


if __name__ == "__main__":
    raise SystemExit(main())
