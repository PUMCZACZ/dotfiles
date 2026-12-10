#!/usr/bin/env python3
"""spec-flow test telemetry: which tests actually stop agents from breaking things.

`run_tests` (flow.sh) snapshots the working tree (`snap`), runs the test
command with a JUnit report and calls `observe`. Classification comes from git,
not from the agent:

- catch:     the test passed before (in an earlier run, or its name is in its
             file as committed at HEAD), then failed on tree A, now passes on tree B, and the
             diff A..B does not touch the test's file: the code was fixed.
- rewritten: same, but the diff touches the test's file: the test was changed
             to pass. Logged, never ranked.
- flaky:     the result flipped while the tree stayed the same.

A brand-new proof test going red first never counts: it never passed before.
A run where most previously passing tests fail at once is treated as an
environment failure (database down, timeout) and changes nothing.

Files (in the telemetry dir, `.spec-flow/telemetry` or `paths.telemetry`):
- `test-catches.jsonl`: append-only events (catch, flaky, rewritten, env)
- `test-state.json`: last known result per test
"""

import argparse
import fcntl
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from contextlib import contextmanager
from datetime import date
from pathlib import Path

FLAKY_WEIGHT = 2
ENV_MIN_TESTS = 3
ENV_RATIO = 0.5
RANKED = ("catch", "flaky")
EXTENSIONS = re.compile(r"\.(php|py|ts|tsx|js|jsx|mjs|go|rb|swift|kt|java|cs|rs)$")


# --- names -------------------------------------------------------------------

def normalize(test):
    """One id per test whatever the runner calls it: `tests.WebhookTest::test_retries`."""
    test = test.strip()
    if "::" in test:
        cls, name = test.rsplit("::", 1)
    else:
        cls, name = "", test
    cls = EXTENSIONS.sub("", cls.replace("\\", ".").replace("/", ".")).strip(".")
    return f"{cls}::{name}" if cls else name


# --- storage -----------------------------------------------------------------

def append(path, event):
    path.parent.mkdir(parents=True, exist_ok=True)
    event.setdefault("date", date.today().isoformat())
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")


def read_events(path):
    if not path.is_file():
        return []
    events = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if raw:
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
    return events


@contextmanager
def locked_state(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        yield state
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(path)


# --- git ---------------------------------------------------------------------

def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def changed_between(repo, a, b):
    out = git(repo, "diff", "--name-only", a, b)
    return set(out.stdout.split()) if out.returncode == 0 else None


def tree_files(repo, tree):
    out = git(repo, "ls-tree", "-r", "--name-only", tree)
    return out.stdout.split() if out.returncode == 0 else []


def committed(repo, path, test):
    """The test existed before this work: its name is in the file as committed at HEAD."""
    if not path:
        return False
    out = git(repo, "show", f"HEAD:{path}")
    if out.returncode != 0:
        return False
    name = re.split(r"[\[(]| with data set", test.rsplit("::", 1)[-1])[0].strip()
    return bool(name) and name in out.stdout


# --- junit -------------------------------------------------------------------

def junit_cases(report):
    root = ET.parse(report).getroot()
    for suite in root.iter("testsuite"):
        for case in suite.findall("testcase"):
            if case.find("skipped") is not None:
                continue
            failed = case.find("failure") is not None or case.find("error") is not None
            cls = case.get("classname") or case.get("class") or ""
            name = case.get("name") or "?"
            file = case.get("file") or suite.get("file") or ""
            yield normalize(f"{cls}::{name}" if cls else name), ("fail" if failed else "pass"), file, cls


def test_file(repo, file, cls, files):
    """Repo-relative path of the test's source file, or '' when unknown."""
    if file:
        p = Path(file)
        if p.is_absolute():
            try:
                return str(p.resolve().relative_to(Path(repo).resolve()))
            except ValueError:
                return ""
        return file
    parts = [x for x in re.split(r"[.\\/:]+", cls) if x]
    stems = {EXTENSIONS.sub("", f): f for f in files}
    for k in range(len(parts), 0, -1):
        cand = "/".join(parts[:k])
        if cand in stems:
            return stems[cand]
        for stem, f in stems.items():
            if stem.endswith("/" + cand):
                return f
    return ""


def proof_files(tdir):
    out = set()
    if tdir and tdir.is_dir():
        for task in (tdir / "tasks").glob("T*.md"):
            m = re.search(r"^proof:\s*(\S+)", task.read_text(encoding="utf-8"), re.MULTILINE)
            if m:
                out.add(m.group(1))
    return out


def doing_tasks(tdir):
    out = []
    if tdir and tdir.is_dir():
        for task in sorted((tdir / "tasks").glob("T*.md")):
            text = task.read_text(encoding="utf-8")
            if re.search(r"^status:\s*doing$", text, re.MULTILINE):
                m = re.search(r"^id:\s*(\S+)", text, re.MULTILINE)
                if m:
                    out.append(m.group(1))
    return ",".join(out)


# --- commands ----------------------------------------------------------------

def cmd_observe(args):
    events_file = args.dir / "test-catches.jsonl"
    cases = list(junit_cases(args.report))
    if not cases:
        print("telemetry: report has no testcases")
        return 0
    step = args.step or doing_tasks(args.tdir)
    proofs = proof_files(args.tdir)
    files = tree_files(args.repo, args.tree)
    tally = defaultdict(int)
    with locked_state(args.dir / "test-state.json") as state:
        known_pass = [t for t, s, _, _ in cases if state.get(t, {}).get("status") == "pass"]
        broke = [t for t, s, _, _ in cases if s == "fail" and state.get(t, {}).get("status") == "pass"]
        if len(broke) >= ENV_MIN_TESTS and len(broke) >= ENV_RATIO * max(len(known_pass), 1):
            append(events_file, {"type": "env", "tree": args.tree, "failed": len(broke), "ticket": args.ticket})
            print(f"telemetry: {len(broke)} of {len(known_pass)} passing tests failed at once; treated as environment, nothing recorded")
            return 0
        for test, status, file, cls in cases:
            prev = state.get(test, {})
            path = test_file(args.repo, file, cls, files)
            passed_before = prev.get("passed_before", False) or prev.get("status") == "pass"
            entry = {"status": status, "tree": args.tree, "file": path, "passed_before": passed_before}
            if status == "fail":
                entry["failed_tree"] = prev.get("failed_tree") if prev.get("status") == "fail" else args.tree
                entry["established"] = prev.get("established") if prev.get("status") == "fail" else (passed_before or committed(args.repo, path, test))
            if prev.get("flaky_tree"):
                entry["flaky_tree"] = prev["flaky_tree"]
            if prev.get("status") and prev["status"] != status and prev.get("tree") == args.tree:
                if prev.get("flaky_tree") != args.tree:  # one flaky mark per test and tree, not one per flip
                    append(events_file, {"type": "flaky", "test": test, "tree": args.tree, "ticket": args.ticket, "step": step})
                    tally["flaky"] += 1
                entry["flaky_tree"] = args.tree
            elif prev.get("status") == "fail" and status == "pass":
                kind = classify(args, prev, path, proofs)
                if kind:
                    append(events_file, {
                        "type": kind, "test": test, "file": path, "ticket": args.ticket, "step": step,
                        "failed_tree": prev.get("failed_tree"), "fixed_tree": args.tree,
                    })
                    tally[kind] += 1
            state[test] = entry
    fails = sum(1 for _, s, _, _ in cases if s == "fail")
    summary = ", ".join(f"{n} {k}" for k, n in sorted(tally.items())) or "no change"
    print(f"telemetry: {len(cases)} tests, {fails} failing; {summary}")
    return 0


def classify(args, prev, path, proofs):
    if not prev.get("established"):
        return ""  # never passed before it failed: a new proof test going green
    if path and path in proofs:
        return ""
    if not path:
        return ""  # cannot tell whether the test was edited: record nothing
    changed = changed_between(args.repo, prev.get("failed_tree", ""), args.tree)
    if changed is None:
        return ""
    return "rewritten" if path in changed else "catch"


def cmd_record(args):
    for test in args.tests:
        append(args.dir / "test-catches.jsonl", {
            "type": args.command, "test": normalize(test), "ticket": args.ticket, "step": args.step,
            "note": args.note, "manual": True,
        })
    print(f"{len(args.tests)} {args.command} recorded")
    return 0


def cmd_rank(args):
    stats = defaultdict(lambda: {"catch": 0, "flaky": 0, "rewritten": 0, "tickets": set(), "last": ""})
    for e in read_events(args.dir / "test-catches.jsonl"):
        kind = e.get("type")
        if kind not in ("catch", "flaky", "rewritten"):
            continue
        s = stats[normalize(e.get("test", "?"))]
        s[kind] += 1
        if e.get("ticket"):
            s["tickets"].add(e["ticket"])
        s["last"] = max(s["last"], e.get("date", ""))
    rows = [(t, s) for t, s in stats.items() if s["catch"] or s["flaky"]]
    if not rows:
        print("no test telemetry yet")
        return 0
    rows.sort(key=lambda kv: (-(kv[1]["catch"] - FLAKY_WEIGHT * kv[1]["flaky"]), -len(kv[1]["tickets"]), kv[0]))
    for test, s in rows[: args.limit]:
        score = s["catch"] - FLAKY_WEIGHT * s["flaky"]
        extra = "".join(
            f", {s[k]} {k}" for k in ("flaky", "rewritten") if s[k]
        )
        print(f"- {score:+d} `{test}` ({s['catch']} catches in {len(s['tickets'])} tickets{extra}, last {s['last'] or '-'})")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="spec-flow test telemetry")
    parser.add_argument("--dir", required=True, type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    obs = sub.add_parser("observe")
    obs.add_argument("report", type=Path)
    obs.add_argument("--tree", required=True)
    obs.add_argument("--repo", required=True, type=Path)
    obs.add_argument("--tdir", type=Path)
    obs.add_argument("--ticket", default="")
    obs.add_argument("--step", default="")
    for name in RANKED:
        rec = sub.add_parser(name)
        rec.add_argument("tests", nargs="+")
        rec.add_argument("--ticket", default="")
        rec.add_argument("--step", default="")
        rec.add_argument("--note", default="")
    rank = sub.add_parser("rank")
    rank.add_argument("--limit", type=int, default=20)

    args = parser.parse_args(argv)
    if args.command == "observe":
        return cmd_observe(args)
    if args.command in RANKED:
        return cmd_record(args)
    return cmd_rank(args)


if __name__ == "__main__":
    sys.exit(main())
