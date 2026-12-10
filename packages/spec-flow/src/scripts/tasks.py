#!/usr/bin/env python3
"""spec-flow tasks: each plan step as its own small file a fresh agent can finish.

A task lives in `.spec-flow/tickets/<ID>-<slug>/tasks/T<n>-<slug>.md`:

    ---
    id: T2
    ticket: CP-12
    title: RetryPolicy value object
    status: todo
    size: M
    needs: [T1]
    waits: [D-4]
    decisions: [D-3]
    files: [app/Jobs/RetryPolicy.php, tests/Unit/RetryPolicyTest.php]
    proof: tests/Unit/RetryPolicyTest.php
    ---

    # T2 — RetryPolicy value object

    ## Goal
    ## Rules
    ## Done when
    ## Notes
    ## Log

The developer of a task reads only this file: its goal, the ticket's Goal
Anchor line, the rules matching its files and the decisions it cites. `size`
picks the model (`resolve_model developer ... --size`), `needs` and `waits`
decide when it can start (`ready`), and `plan` mirrors all tasks into the
ticket's `## Plan` so spec.md stays the overview.
"""

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decisions  # noqa: E402
import rules  # noqa: E402

SIZES = ("S", "M", "L", "XL")
STATUSES = ("todo", "doing", "blocked", "done")
LISTS = ("needs", "waits", "decisions", "files")
ID_RE = re.compile(r"^T([0-9]+)$")
SPLIT_FILES = 15  # past this many files a task is hard to review in one sitting, whatever its size
PLAN_START, PLAN_END = "<!-- tasks -->", "<!-- /tasks -->"
BOX = {"todo": " ", "doing": "~", "blocked": "!", "done": "x"}


class Task:
    def __init__(self, path, fields, body):
        self.path = path
        self.fields = fields
        self.body = body

    def __getattr__(self, name):
        fields = self.__dict__.get("fields", {})
        if name in fields:
            return fields[name]
        raise AttributeError(name)

    @property
    def num(self):
        m = ID_RE.match(self.id)
        return int(m.group(1)) if m else 0

    def refs(self):
        parts = [self.size + (f" → {self.model}" if self.model else "")]
        parts += [f"#{d}" for d in self.decisions]
        parts += [f"needs {n}" for n in self.needs]
        parts += [f"waits #{w}" for w in self.waits]
        return " · ".join(parts)


# --- file format --------------------------------------------------------------

def parse_list(raw):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [x.strip() for x in raw.split(",") if x.strip()]


def load(path):
    text = path.read_text(encoding="utf-8")
    fm, body = rules.split_frontmatter(text)
    fields = {"id": "", "ticket": "", "title": "", "status": "todo", "size": "M", "proof": "", "model": "", "effort": ""}
    for key, val in fm.items():
        fields[key] = parse_list(val) if key in LISTS else val
    for key in LISTS:
        fields.setdefault(key, [])
    return Task(path, fields, body)


def load_all(tdir):
    folder = tdir / "tasks"
    if not folder.is_dir():
        return []
    tasks = [load(p) for p in folder.glob("T*.md")]
    return sorted(tasks, key=lambda t: t.num)


def find(tasks, tid):
    for t in tasks:
        if t.id == tid:
            return t
    raise SystemExit(f"no task {tid}")


def fmt_list(items):
    return "[" + ", ".join(items) + "]"


def set_field(path, key, value):
    lines = path.read_text(encoding="utf-8").splitlines()
    fences = 0
    for i, line in enumerate(lines):
        if line == "---":
            fences += 1
            if fences == 2:
                break
            continue
        if fences == 1 and line.startswith(f"{key}:"):
            lines[i] = f"{key}: {value}"
            break
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def log(path, message):
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    text = path.read_text(encoding="utf-8").rstrip("\n")
    path.write_text(f"{text}\n- {stamp} — {message}\n", encoding="utf-8")


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", rules.unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode())
    return slug.strip("-")[:40].strip("-") or "task"


def goal_anchor_line(spec):
    if not spec or not spec.is_file():
        return ""
    m = re.search(r"^- \*\*Cel:\*\*\s*(.+)$", spec.read_text(encoding="utf-8"), re.MULTILINE)
    return m.group(1).strip() if m else ""


def rules_digest(args, files):
    config = rules.load_config(args.config) if args.config else {}
    loaded = rules.load_rules(args.rules_dir, config) if args.rules_dir else []
    paths = [rules.normalize_path(f) for f in files]
    hits = [r for r in rules.ordered(loaded) if rules.applies(r, paths)]
    return [r.line() for r in hits] or ["- none: no rule matches this task's files"]


def decision_digest(ledger, cited, waits):
    lines = []
    for did in cited + waits:
        d = ledger.get(did)
        if d is None:
            lines.append(f"- `{did}` (not in the ledger)")
            continue
        lines.append(d.line())
        if d.why and d.status == "decided":
            lines.append(f"  why: {d.why}")
    if waits:
        lines.append(f"- Start only when {', '.join('#' + w for w in waits)} is answered (`task_ready`).")
    return lines or ["- none cited"]


def ledger_state(args):
    if not args.ledger:
        return {}
    return decisions.fold(decisions.read_events(args.ledger))


# --- commands -----------------------------------------------------------------

def cmd_add(args):
    if args.size not in SIZES:
        raise SystemExit(f"size must be one of {', '.join(SIZES)}")
    if not args.files:
        raise SystemExit("a task names the files it creates or changes (after --)")
    tasks = load_all(args.tdir)
    known = {t.id for t in tasks}
    for n in args.needs:
        if n not in known:
            raise SystemExit(f"needs {n}: no such task in {args.tdir.name}")
    ledger = ledger_state(args)
    for d in args.decision + args.waits:
        if ledger and d not in ledger:
            raise SystemExit(f"{d} is not in the decision ledger")
    tid = f"T{max((t.num for t in tasks), default=0) + 1}"
    path = args.tdir / "tasks" / f"{tid}-{slugify(args.title)}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    anchor = goal_anchor_line(args.spec)
    goal = args.goal or args.title
    proof = args.proof or ""
    done = [f"- Proof test passes: `{proof}` (seen red first)" if proof else "- Proof test named and passing (seen red first)"]
    done += ["- `commands.singleTest`, `commands.lint` and `rules_check` on the files above are green"]
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    path.write_text(
        "\n".join([
            "---",
            f"id: {tid}",
            f"ticket: {args.ticket}",
            f"title: {args.title}",
            "status: todo",
            f"size: {args.size}",
            f"needs: {fmt_list(args.needs)}",
            f"waits: {fmt_list(args.waits)}",
            f"decisions: {fmt_list(args.decision)}",
            f"files: {fmt_list(args.files)}",
            f"proof: {proof}",
            *([f"model: {args.model}"] if args.model else []),
            *([f"effort: {args.effort}"] if args.effort else []),
            "---",
            "",
            f"# {tid} — {args.title}",
            "",
            "## Goal",
            "",
            goal,
            "",
            f"Ticket goal: {anchor}" if anchor else f"Ticket goal: see {args.ticket} Goal Anchor",
            "",
            "## Decisions",
            "",
            *decision_digest(ledger, args.decision, args.waits),
            "",
            "## Rules",
            "",
            *rules_digest(args, args.files),
            "",
            "## Done when",
            "",
            *done,
            "",
            "## Notes",
            "",
            "## Log",
            "",
            f"- {stamp} — opened",
            "",
        ]),
        encoding="utf-8",
    )
    print(f"{tid}\t{path}")
    return 0


def cmd_list(args):
    tasks = load_all(args.tdir)
    if not tasks:
        print("no tasks")
        return 0
    for t in tasks:
        print(f"- [{BOX.get(t.status, ' ')}] {t.id} {t.title} ({t.refs()})")
    return 0


def blockers(task, tasks, ledger):
    status = {t.id: t.status for t in tasks}
    out = [n for n in task.needs if status.get(n) != "done"]
    for w in task.waits:
        d = ledger.get(w)
        if d is None or d.status != "decided":
            out.append(f"#{w}")
    return out


def cmd_ready(args):
    tasks = load_all(args.tdir)
    ledger = ledger_state(args)
    ready = [t for t in tasks if t.status == "todo" and not blockers(t, tasks, ledger)]
    for t in ready:
        print(f"{t.id}\t{t.size}\t{t.title}")
    if not ready:
        waiting = [t for t in tasks if t.status == "todo"]
        if waiting:
            for t in waiting:
                print(f"# {t.id} waits on {', '.join(blockers(t, tasks, ledger))}", file=sys.stderr)
            return 1
        print("# no task left to start", file=sys.stderr)
        return 1
    return 0


def cmd_set(args):
    if args.status not in STATUSES:
        raise SystemExit(f"status must be one of {', '.join(STATUSES)}")
    tasks = load_all(args.tdir)
    t = find(tasks, args.id)
    if args.status in ("doing", "done"):
        open_blockers = blockers(t, tasks, ledger_state(args))
        if open_blockers and t.status == "todo":
            raise SystemExit(f"{t.id} cannot start: waits on {', '.join(open_blockers)}")
    set_field(t.path, "status", args.status)
    log(t.path, f"{args.status}{': ' + args.why if args.why else ''}")
    print(f"{t.id} {args.status}")
    return 0


def cmd_path(args):
    print(find(load_all(args.tdir), args.id).path)
    return 0


def cmd_plan(args):
    tasks = load_all(args.tdir)
    block = [PLAN_START] + [f"- [{BOX.get(t.status, ' ')}] {t.id} — {t.title} ({t.refs()})" for t in tasks] + [PLAN_END]
    text = args.spec.read_text(encoding="utf-8")
    if PLAN_START in text and PLAN_END in text:
        head, rest = text.split(PLAN_START, 1)
        _, tail = rest.split(PLAN_END, 1)
        text = head + "\n".join(block) + tail
    elif "\n## Plan\n" in text:
        text = text.replace("\n## Plan\n", "\n## Plan\n\n" + "\n".join(block) + "\n", 1)
    else:
        raise SystemExit(f"{args.spec} has no ## Plan section")
    args.spec.write_text(text, encoding="utf-8")
    done = sum(1 for t in tasks if t.status == "done")
    print(f"{done}/{len(tasks)} tasks done")
    return 0


def cmd_lint(args):
    tasks = load_all(args.tdir)
    ledger = ledger_state(args)
    ids = {t.id for t in tasks}
    errors, warnings = [], []
    for t in tasks:
        where = t.path.name
        if t.size not in SIZES:
            errors.append(f"{where}: size '{t.size}' is not one of {', '.join(SIZES)}")
        if t.status not in STATUSES:
            errors.append(f"{where}: status '{t.status}' is not one of {', '.join(STATUSES)}")
        for n in t.needs:
            if n not in ids:
                errors.append(f"{where}: needs unknown task {n}")
        for d in t.decisions + t.waits:
            entry = ledger.get(d)
            if ledger and entry is None:
                errors.append(f"{where}: cites {d}, not in the ledger")
            elif entry is not None and entry.status == "superseded":
                errors.append(f"{where}: cites {d}, superseded by {entry.superseded_by}")
        if not t.files:
            errors.append(f"{where}: names no files")
        elif len(t.files) > SPLIT_FILES:
            warnings.append(f"{where}: {len(t.files)} files; consider splitting it so a review stays readable")
        if not t.proof:
            warnings.append(f"{where}: no proof test")
    graph = {t.id: t.needs for t in tasks}
    state = {}

    def visit(node, trail):
        if state.get(node) == "done":
            return
        if state.get(node) == "active":
            errors.append(f"dependency cycle: {' -> '.join(trail + [node])}")
            return
        state[node] = "active"
        for nxt in graph.get(node, []):
            visit(nxt, trail + [node])
        state[node] = "done"

    for node in graph:
        visit(node, [])
    for e in errors:
        print(f"error: {e}")
    for w in warnings:
        print(f"warning: {w}")
    print(f"{len(tasks)} tasks; {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="spec-flow tasks")
    parser.add_argument("--tdir", required=True, type=Path)
    parser.add_argument("--spec", type=Path)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--rules-dir", type=Path)
    parser.add_argument("--config", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add")
    add.add_argument("--ticket", required=True)
    add.add_argument("--title", required=True)
    add.add_argument("--size", default="M")
    add.add_argument("--goal", default="")
    add.add_argument("--proof", default="")
    add.add_argument("--model", default="", help="pin this task: a tier (fast, balanced, strong, max) or a model name")
    add.add_argument("--effort", default="")
    add.add_argument("--needs", action="append", default=[])
    add.add_argument("--waits", action="append", default=[])
    add.add_argument("--decision", action="append", default=[])
    add.add_argument("files", nargs="*")
    sub.add_parser("list")
    sub.add_parser("ready")
    st = sub.add_parser("set")
    st.add_argument("id")
    st.add_argument("status")
    st.add_argument("--why", default="")
    pth = sub.add_parser("path")
    pth.add_argument("id")
    sub.add_parser("plan")
    sub.add_parser("lint")

    args = parser.parse_args(argv)
    handlers = {"add": cmd_add, "list": cmd_list, "ready": cmd_ready, "set": cmd_set, "path": cmd_path, "plan": cmd_plan, "lint": cmd_lint}
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
