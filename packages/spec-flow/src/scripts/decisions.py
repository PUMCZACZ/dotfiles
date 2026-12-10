#!/usr/bin/env python3
"""spec-flow decision ledger: every product or architecture choice gets an id.

The ledger is one append-only JSON Lines file (`.spec-flow/decisions.jsonl`).
Each line is an event, so parallel agents can append without rewriting:

    {"type": "decision", "id": "D-3", "question": "...", "pick": "...", "why": "...",
     "scope": ["app/Jobs/**"], "source": "owner", "ticket": "CP-12", "date": "2026-12-10"}
    {"type": "open", "id": "D-4", "question": "...", "options": ["A", "B"], "ticket": "CP-12", ...}
    {"type": "answer", "id": "D-4", "pick": "A", "why": "...", "source": "owner", ...}
    {"type": "cite", "id": "D-3", "ticket": "CP-12", "where": "step 2", ...}
    {"type": "refute", "id": "D-3", "ticket": "CP-14", "why": "...", ...}
    {"type": "confirm", "id": "D-3", ...}
    {"type": "supersede", "id": "D-3", "by": "D-9", ...}

Agents look a question up (`find`) before asking the owner. When the ledger has
no answer they record it as `open` and keep working on what does not depend on
it. Citations rank decisions; a refute costs more than a cite earns, so a wrong
decision that agents keep repeating rises to the owner instead of hardening.
"""

import argparse
import fnmatch
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

REFUTE_WEIGHT = 3
ID_RE = re.compile(r"^D-([0-9]+)$")
STOP = {"the", "and", "for", "with", "that", "this", "czy", "jak", "nie", "jest", "przy", "dla"}


class Decision:
    def __init__(self, did):
        self.id = did
        self.question = ""
        self.options = []
        self.pick = ""
        self.why = ""
        self.scope = []
        self.source = ""
        self.ticket = ""
        self.date = ""
        self.status = "open"
        self.confirmed = False
        self.superseded_by = ""
        self.cites = []
        self.refutes = []

    @property
    def score(self):
        return len(self.cites) - REFUTE_WEIGHT * len(self.refutes)

    @property
    def tickets(self):
        return sorted({c.get("ticket", "") for c in self.cites if c.get("ticket")})

    @property
    def needs_owner(self):
        if self.status == "open":
            return True
        if self.status != "decided":
            return False
        return bool(self.refutes) or (not self.confirmed and self.source != "owner")

    def line(self):
        if self.status == "open":
            opts = f" [{' | '.join(self.options)}]" if self.options else ""
            return f"- `{self.id}` OPEN {self.question}{opts} ({self.ticket or '-'})"
        tail = []
        if self.cites:
            tail.append(f"{len(self.cites)} cites")
        if self.refutes:
            tail.append(f"{len(self.refutes)} refuted")
        if self.status == "superseded":
            tail.append(f"superseded by {self.superseded_by}")
        who = "owner" if self.confirmed or self.source == "owner" else (self.source or "agent")
        extra = f" · {', '.join(tail)}" if tail else ""
        return f"- `{self.id}` {self.question} → {self.pick} ({who}{extra})"


# --- storage -----------------------------------------------------------------

def read_events(path):
    events = []
    if not path.is_file():
        return events
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        raw = raw.strip()
        if not raw:
            continue
        try:
            events.append(json.loads(raw))
        except json.JSONDecodeError:
            print(f"warning: {path}:{n} is not JSON; skipped", file=sys.stderr)
    return events


def append(path, event):
    path.parent.mkdir(parents=True, exist_ok=True)
    event.setdefault("date", date.today().isoformat())
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")


def fold(events):
    ledger = {}
    for e in events:
        did = e.get("id", "")
        kind = e.get("type")
        if kind in ("decision", "open"):
            d = ledger.setdefault(did, Decision(did))
            d.question = e.get("question", d.question)
            d.options = e.get("options", d.options)
            d.scope = e.get("scope", d.scope)
            d.source = e.get("source", d.source)
            d.ticket = e.get("ticket", d.ticket)
            d.date = e.get("date", d.date)
            if kind == "decision":
                d.pick = e.get("pick", "")
                d.why = e.get("why", "")
                d.status = "decided"
            continue
        d = ledger.get(did)
        if d is None:
            continue
        if kind == "answer":
            d.pick = e.get("pick", "")
            d.why = e.get("why", d.why)
            d.source = e.get("source", "owner")
            d.status = "decided"
        elif kind == "cite":
            d.cites.append(e)
        elif kind == "refute":
            d.refutes.append(e)
        elif kind == "confirm":
            d.confirmed = True
            d.refutes = []
        elif kind == "supersede":
            d.status = "superseded"
            d.superseded_by = e.get("by", "")
    return ledger


def next_id(ledger):
    nums = [int(m.group(1)) for m in (ID_RE.match(k) for k in ledger) if m]
    return f"D-{max(nums, default=0) + 1}"


def need(ledger, did, *statuses):
    d = ledger.get(did)
    if d is None:
        raise SystemExit(f"no decision {did}")
    if statuses and d.status not in statuses:
        raise SystemExit(f"{did} is {d.status}, expected {' or '.join(statuses)}")
    return d


# --- search ------------------------------------------------------------------

def words(text):
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", text) if len(w) > 2 and w not in STOP}


def normalize_path(path):
    path = path.strip()
    while path.startswith("./"):
        path = path[2:]
    return path


def scope_hits(scope, path):
    if scope == "*":
        return True
    pattern = scope + "**" if scope.endswith("/") else scope
    if fnmatch.fnmatchcase(path, pattern):
        return True
    return pattern.startswith(path.rstrip("/") + "/")


def relevance(d, terms, paths):
    text = words(" ".join([d.question, d.pick, d.why, " ".join(d.options)]))
    hits = len(terms & text) if terms else 0
    in_scope = bool(paths) and any(scope_hits(s, p) for s in d.scope for p in paths)
    if terms and not hits and not in_scope:
        return 0
    if paths and not terms and not in_scope:
        return 0
    return hits * 10 + (5 if in_scope else 0) + max(d.score, 0)


# --- commands ----------------------------------------------------------------

def cmd_add(args, ledger):
    if not args.question.strip() or not args.pick.strip():
        raise SystemExit("add wants --question and --pick")
    did = next_id(ledger)
    append(args.file, {
        "type": "decision", "id": did, "question": args.question.strip(), "pick": args.pick.strip(),
        "why": args.why.strip(), "scope": args.scope, "source": args.source, "ticket": args.ticket,
    })
    print(did)
    return 0


def cmd_ask(args, ledger):
    if not args.question.strip():
        raise SystemExit("ask wants --question")
    terms = words(args.question)
    for d in ledger.values():
        if d.status == "open" and terms and words(d.question) == terms:
            print(d.id)
            return 0
    did = next_id(ledger)
    append(args.file, {
        "type": "open", "id": did, "question": args.question.strip(), "options": args.option,
        "scope": args.scope, "source": args.source, "ticket": args.ticket,
    })
    print(did)
    return 0


def cmd_answer(args, ledger):
    need(ledger, args.id, "open", "decided")
    append(args.file, {"type": "answer", "id": args.id, "pick": args.pick, "why": args.why, "source": args.source})
    print(f"{args.id} decided: {args.pick}")
    return 0


def cmd_cite(args, ledger):
    for did in args.ids:
        d = need(ledger, did)
        if d.status == "superseded":
            print(f"warning: {did} is superseded by {d.superseded_by}; cite that instead", file=sys.stderr)
            return 1
        if d.status == "open":
            print(f"warning: {did} is still open; the work that cites it waits on the owner", file=sys.stderr)
        append(args.file, {"type": "cite", "id": did, "ticket": args.ticket, "where": args.where})
    return 0


def cmd_refute(args, ledger):
    need(ledger, args.id, "decided")
    if not args.why.strip():
        raise SystemExit("refute wants --why: what the decision broke, with path:line or the failing test")
    append(args.file, {"type": "refute", "id": args.id, "ticket": args.ticket, "why": args.why.strip()})
    print(f"{args.id} refuted: goes to the owner's review queue")
    return 0


def cmd_confirm(args, ledger):
    need(ledger, args.id, "decided")
    append(args.file, {"type": "confirm", "id": args.id})
    print(f"{args.id} confirmed by owner")
    return 0


def cmd_supersede(args, ledger):
    need(ledger, args.id)
    need(ledger, args.by, "decided")
    append(args.file, {"type": "supersede", "id": args.id, "by": args.by})
    print(f"{args.id} superseded by {args.by}")
    return 0


def cmd_find(args, ledger):
    terms = words(" ".join(args.terms))
    paths = [normalize_path(p) for p in args.path]
    shown = 0
    ranked = sorted(ledger.values(), key=lambda d: relevance(d, terms, paths), reverse=True)
    for d in ranked:
        if d.status == "superseded" and not args.all:
            continue
        if (terms or paths) and relevance(d, terms, paths) == 0:
            continue
        print(d.line())
        if d.why and d.status == "decided":
            print(f"  why: {d.why}")
        shown += 1
        if shown >= args.limit:
            break
    if not shown:
        print("no decision matches: ask the owner or record it with decision_ask")
        return 1
    return 0


def cmd_review(args, ledger):
    """What deserves the owner's attention, most urgent first."""
    queue = [d for d in ledger.values() if d.needs_owner]
    blocking = sorted((d for d in queue if d.status == "open"), key=lambda d: -len(d.cites))
    refuted = sorted((d for d in queue if d.status == "decided" and d.refutes), key=lambda d: -len(d.refutes))
    relied = sorted(
        (d for d in queue if d.status == "decided" and not d.refutes and d.cites),
        key=lambda d: (-len(d.tickets), -len(d.cites)),
    )
    sections = [("Open (waiting on owner)", blocking), ("Refuted by agents", refuted), ("Agent decisions others rely on", relied)]
    printed = 0
    for title, items in sections:
        items = items[: args.limit]
        if not items:
            continue
        print(f"## {title}")
        for d in items:
            print(d.line())
            for r in d.refutes[-2:]:
                print(f"  refuted ({r.get('ticket') or '-'}): {r.get('why', '')}")
        print()
        printed += len(items)
    if not printed:
        print("nothing waits on the owner")
    return 0


def cmd_list(args, ledger):
    for d in sorted(ledger.values(), key=lambda d: int(ID_RE.match(d.id).group(1)) if ID_RE.match(d.id) else 0):
        if d.status == "superseded" and not args.all:
            continue
        if args.open and d.status != "open":
            continue
        print(d.line())
    return 0


def cmd_show(args, ledger):
    d = need(ledger, args.id)
    print(d.line())
    for label, value in (("why", d.why), ("scope", ", ".join(d.scope)), ("ticket", d.ticket), ("date", d.date)):
        if value:
            print(f"  {label}: {value}")
    for c in d.cites:
        print(f"  cited by {c.get('ticket') or '-'} {c.get('where', '')} ({c.get('date', '')})")
    for r in d.refutes:
        print(f"  refuted by {r.get('ticket') or '-'}: {r.get('why', '')} ({r.get('date', '')})")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="spec-flow decision ledger")
    parser.add_argument("--file", required=True, type=Path)
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add")
    add.add_argument("--question", required=True)
    add.add_argument("--pick", required=True)
    add.add_argument("--why", default="")
    add.add_argument("scope", nargs="*")
    add.add_argument("--source", default="agent")
    add.add_argument("--ticket", default="")
    ask = sub.add_parser("ask")
    ask.add_argument("--question", required=True)
    ask.add_argument("option", nargs="*")
    ask.add_argument("--scope", action="append", default=[])
    ask.add_argument("--source", default="agent")
    ask.add_argument("--ticket", default="")
    answer = sub.add_parser("answer")
    answer.add_argument("id")
    answer.add_argument("--pick", required=True)
    answer.add_argument("--why", default="")
    answer.add_argument("--source", default="owner")
    cite = sub.add_parser("cite")
    cite.add_argument("ids", nargs="+")
    cite.add_argument("--ticket", default="")
    cite.add_argument("--where", default="")
    refute = sub.add_parser("refute")
    refute.add_argument("id")
    refute.add_argument("--why", required=True)
    refute.add_argument("--ticket", default="")
    confirm = sub.add_parser("confirm")
    confirm.add_argument("id")
    supersede = sub.add_parser("supersede")
    supersede.add_argument("id")
    supersede.add_argument("--by", required=True)
    find = sub.add_parser("find")
    find.add_argument("terms", nargs="*")
    find.add_argument("--path", action="append", default=[])
    find.add_argument("--limit", type=int, default=5)
    find.add_argument("--all", action="store_true")
    review = sub.add_parser("review")
    review.add_argument("--limit", type=int, default=10)
    lst = sub.add_parser("list")
    lst.add_argument("--open", action="store_true")
    lst.add_argument("--all", action="store_true")
    show = sub.add_parser("show")
    show.add_argument("id")

    args = parser.parse_args(argv)
    ledger = fold(read_events(args.file))
    handlers = {
        "add": cmd_add, "ask": cmd_ask, "answer": cmd_answer, "cite": cmd_cite, "refute": cmd_refute,
        "confirm": cmd_confirm, "supersede": cmd_supersede, "find": cmd_find, "review": cmd_review,
        "list": cmd_list, "show": cmd_show,
    }
    return handlers[args.command](args, ledger)


if __name__ == "__main__":
    sys.exit(main())
