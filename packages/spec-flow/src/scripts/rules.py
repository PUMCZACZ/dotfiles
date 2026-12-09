#!/usr/bin/env python3
"""spec-flow rules: one Markdown file per rule, selected by path scope.

A rule file looks like:

    ---
    id: ios-mvvm
    scope: ios/**
    severity: blocks
    source: UNB-12
    added: 2026-12-09
    check: ast-grep
    fix: Move logic into the view model; the view only binds state.
    ---

    iOS screens are MVVM: view, view model and view-model tests; no logic in views.

    ## Why
    ...

The first paragraph of the body is the rule statement: the only part agents
load by default. Everything below it (why, examples) is read on demand.

`check` makes the rule deterministic. Either a shell command run from the repo
root (exit 0 = pass; `{files}` expands to the changed files in scope), or
`ast-grep`, which scans those files with the ast-grep rule `<id>.yml` next to
the rule file. `fix` is the hint printed when the check fails.
"""

import argparse
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import unicodedata
from datetime import date
from pathlib import Path

GLOBAL = "*"
SEVERITIES = ("blocks", "should")
GLOBAL_BUDGET = 8
DUPLICATE_THRESHOLD = 0.6
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
AST_GREP = "ast-grep"  # the nix build pins this to the packaged binary
CHECK_TIMEOUT = 300


class Rule:
    def __init__(self, rid, scopes, severity, source, statement, path, legacy=False, check="", fix=""):
        self.id = rid
        self.scopes = scopes
        self.severity = severity
        self.source = source
        self.statement = statement
        self.path = path
        self.legacy = legacy
        self.check = check
        self.fix = fix

    @property
    def ast_rule(self):
        return self.path.with_suffix(".yml") if self.path else None

    @property
    def is_global(self):
        return GLOBAL in self.scopes

    def line(self):
        scope = ", ".join(self.scopes)
        checked = " · checked" if self.check else ""
        return f"- `{self.id}` ({self.severity} · {scope}{checked}) {self.statement}"


# --- parsing -----------------------------------------------------------------

def parse_scopes(raw):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    scopes = [s.strip().strip("'\"") for s in raw.split(",")]
    scopes = [s for s in scopes if s]
    return scopes or [GLOBAL]


def first_paragraph(body):
    lines = []
    for raw in body.splitlines():
        line = raw.strip()
        if line.startswith("#"):
            if lines:
                break
            continue
        if not line:
            if lines:
                break
            continue
        lines.append(line)
    return " ".join(lines)


def split_frontmatter(text):
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    meta = {}
    for line in text[4:end].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    return meta, text[end + 4:]


def parse_rule(path):
    meta, body = split_frontmatter(path.read_text(encoding="utf-8"))
    return Rule(
        rid=meta.get("id") or path.stem,
        scopes=parse_scopes(meta.get("scope", GLOBAL)),
        severity=meta.get("severity", "blocks"),
        source=meta.get("source", ""),
        statement=first_paragraph(body),
        path=path,
        check=meta.get("check", ""),
        fix=meta.get("fix", ""),
    )


def load_config(config_path):
    try:
        return json.loads(Path(config_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def legacy_rules(config):
    raw = (config.get("brownfield") or {}).get("rules") or []
    return [
        Rule(f"legacy-{i}", [GLOBAL], "blocks", "config.json", str(text).strip(), None, legacy=True)
        for i, text in enumerate(raw, 1)
        if str(text).strip()
    ]


def load_rules(rules_dir, config):
    rules = []
    if rules_dir.is_dir():
        rules = [parse_rule(p) for p in sorted(rules_dir.glob("*.md")) if p.name.lower() != "readme.md"]
    return rules + legacy_rules(config)


def ordered(rules):
    return sorted(rules, key=lambda r: (not r.is_global, r.legacy, r.id))


# --- matching ----------------------------------------------------------------

def normalize_path(path):
    path = path.strip()
    while path.startswith("./"):
        path = path[2:]
    return path


def scope_hits(scope, path):
    if scope == GLOBAL:
        return True
    pattern = scope + "**" if scope.endswith("/") else scope
    if fnmatch.fnmatchcase(path, pattern):
        return True
    directory = path.rstrip("/") + "/"
    return pattern.startswith(directory)


def applies(rule, paths):
    if rule.is_global:
        return True
    return any(scope_hits(s, p) for s in rule.scopes for p in paths)


def git_lines(repo, *args):
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [line for line in out.splitlines() if line.strip()]


def changed_paths(repo, base):
    paths = set(git_lines(repo, "diff", "--name-only", f"{base}...HEAD"))
    paths.update(git_lines(repo, "diff", "--name-only", "HEAD"))
    paths.update(git_lines(repo, "ls-files", "--others", "--exclude-standard"))
    return sorted(p for p in paths if not p.startswith(".spec-flow/"))


# --- checks ------------------------------------------------------------------

def ast_grep_binary():
    for candidate in (os.environ.get("SPEC_FLOW_AST_GREP"), AST_GREP):
        if candidate and os.path.isabs(candidate) and os.access(candidate, os.X_OK):
            return candidate
    for name in (os.environ.get("SPEC_FLOW_AST_GREP"), "ast-grep", "sg"):
        found = name and shutil.which(name)
        if found:
            return found
    return None


def files_in_scope(rule, repo, paths):
    hits = []
    for path in paths:
        if (repo / path).is_file() and (rule.is_global or any(scope_hits(s, path) for s in rule.scopes)):
            hits.append(path)
    return hits


def run_shell_check(rule, repo, files):
    quoted = " ".join(shlex.quote(f) for f in files)
    command = rule.check.replace("{files}", quoted)
    try:
        done = subprocess.run(
            ["bash", "-c", command], cwd=repo, capture_output=True, text=True, timeout=CHECK_TIMEOUT
        )
    except subprocess.TimeoutExpired:
        return False, [f"check timed out after {CHECK_TIMEOUT}s: {rule.check}"]
    if done.returncode == 0:
        return True, []
    output = (done.stdout + done.stderr).strip().splitlines()
    return False, output or [f"`{rule.check}` exited {done.returncode}"]


def run_ast_grep(rule_file, repo, files, binary=None):
    """Return (matches, error). Each match is the parsed ast-grep JSON object."""
    binary = binary or ast_grep_binary()
    if not binary:
        return [], "ast-grep not found: install it, or set SPEC_FLOW_AST_GREP"
    try:
        done = subprocess.run(
            [binary, "scan", "--rule", str(rule_file), "--json=stream", *files],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return [], f"ast-grep timed out after {CHECK_TIMEOUT}s"
    matches = []
    for line in done.stdout.splitlines():
        try:
            matches.append(json.loads(line))
        except ValueError:
            continue
    if not matches and done.returncode not in (0, 1):
        return [], (done.stderr.strip() or f"ast-grep exited {done.returncode}")
    return matches, None


def match_location(match, repo):
    path = Path(match.get("file", ""))
    try:
        path = path.resolve().relative_to(repo.resolve())
    except ValueError:
        pass
    line = match.get("range", {}).get("start", {}).get("line", 0) + 1
    return f"{path}:{line}"


def run_ast_check(rule, repo, files):
    if not rule.ast_rule.is_file():
        return False, [f"check is ast-grep but {rule.ast_rule.name} is missing next to the rule"]
    matches, error = run_ast_grep(rule.ast_rule, repo, files)
    if error:
        return False, [error]
    if not matches:
        return True, []
    lines = []
    for m in matches:
        snippet = (m.get("lines") or m.get("text") or "").strip().splitlines()
        text = snippet[0].strip() if snippet else ""
        message = m.get("message") or ""
        lines.append(f"{match_location(m, repo)}: {text}" + (f"  ({message})" if message else ""))
    if not rule.fix:
        notes = {m.get("note") for m in matches if m.get("note")}
        lines.extend(f"note: {n.strip()}" for n in sorted(notes))
    return False, lines


def run_check(rule, repo, files):
    if rule.check.strip() == "ast-grep":
        return run_ast_check(rule, repo, files)
    return run_shell_check(rule, repo, files)


# --- duplicates --------------------------------------------------------------

def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3}


def similarity(a, b):
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def similar_pairs(rules):
    pairs = []
    for i, a in enumerate(rules):
        for b in rules[i + 1:]:
            score = similarity(a.statement, b.statement)
            if score >= DUPLICATE_THRESHOLD:
                pairs.append((a, b, score))
    return pairs


# --- commands ----------------------------------------------------------------

def cmd_list(args, rules):
    for rule in ordered(rules):
        print(rule.line())
    scoped = sum(1 for r in rules if not r.is_global)
    print(f"{len(rules)} rules: {len(rules) - scoped} global, {scoped} scoped", file=sys.stderr)
    return 0


def cmd_match(args, rules):
    paths = [normalize_path(p) for p in args.paths if normalize_path(p)]
    if not paths and args.stdin:
        paths = [normalize_path(p) for p in sys.stdin.read().split() if normalize_path(p)]
    if not paths:
        paths = changed_paths(args.repo, args.base)
    hits = [r for r in ordered(rules) if applies(r, paths)]
    if hits:
        for rule in hits:
            print(rule.line())
    else:
        print(f"- none: no rule matches the {len(paths)} paths checked")
    legacy = sum(1 for r in rules if r.legacy)
    if legacy:
        print(f"note: {legacy} rules still in config.json brownfield.rules; run rules_migrate", file=sys.stderr)
    return 0


def cmd_check(args, rules):
    paths = [normalize_path(p) for p in args.paths if normalize_path(p)]
    if not paths:
        paths = changed_paths(args.repo, args.base)
    checked = [r for r in ordered(rules) if r.check]
    passed = failed = blocking = skipped = 0
    for rule in checked:
        files = files_in_scope(rule, args.repo, paths)
        if not files:
            skipped += 1
            continue
        ok, lines = run_check(rule, args.repo, files)
        if ok:
            passed += 1
            print(f"✓ {rule.id} ({len(files)} files)")
            continue
        failed += 1
        if rule.severity == "blocks":
            blocking += 1
        print(f"✗ {rule.id} ({rule.severity}) {rule.statement}")
        for line in lines[:20]:
            print(f"  {line}")
        if len(lines) > 20:
            print(f"  ... {len(lines) - 20} more")
        if rule.fix:
            print(f"  fix: {rule.fix}")
    unchecked = sum(1 for r in rules if not r.check and not r.legacy)
    print(
        f"checks: {passed} passed, {failed} failed ({blocking} blocking), {skipped} not in scope; "
        f"{unchecked} rules have no check"
    )
    return 1 if blocking else 0


def render_rule_file(rid, scope, severity, source, body):
    return (
        "---\n"
        f"id: {rid}\n"
        f"scope: {scope}\n"
        f"severity: {severity}\n"
        f"source: {source}\n"
        f"added: {date.today().isoformat()}\n"
        "---\n\n"
        f"{body.strip()}\n"
    )


def cmd_add(args, rules):
    if not ID_RE.match(args.id):
        print(f"rule id '{args.id}' must be kebab-case (a-z, 0-9, -)", file=sys.stderr)
        return 1
    if args.severity not in SEVERITIES:
        print(f"severity must be one of {', '.join(SEVERITIES)}", file=sys.stderr)
        return 1
    target = args.dir / f"{args.id}.md"
    if target.exists():
        print(f"rule {args.id} already exists: edit {target} instead", file=sys.stderr)
        return 1
    body = sys.stdin.read()
    statement = first_paragraph(body)
    if not statement:
        print("rule body on stdin is blank: the first paragraph is the rule statement", file=sys.stderr)
        return 1
    for rule in rules:
        score = similarity(statement, rule.statement)
        if score >= DUPLICATE_THRESHOLD:
            print(f"warning: close to `{rule.id}` ({score:.0%}): consider editing it instead", file=sys.stderr)
    args.dir.mkdir(parents=True, exist_ok=True)
    target.write_text(render_rule_file(args.id, args.scope, args.severity, args.source, body), encoding="utf-8")
    print(target)
    return 0


def slugify(text, taken):
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    tokens = re.findall(r"[a-z0-9]+", ascii_text.lower())[:5]
    base = "-".join(tokens)[:48].strip("-") or "rule"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    taken.add(slug)
    return slug


def cmd_migrate(args, rules):
    config = load_config(args.config)
    brownfield = config.get("brownfield") or {}
    raw = [str(t).strip() for t in brownfield.get("rules") or [] if str(t).strip()]
    if not raw:
        print("nothing to migrate: config.json has no brownfield.rules")
        return 0
    existing = [r for r in rules if not r.legacy]
    known = {r.statement for r in existing}
    taken = {r.id for r in existing}
    args.dir.mkdir(parents=True, exist_ok=True)
    created = 0
    for text in raw:
        if first_paragraph(text) in known:
            continue
        rid = slugify(text, taken)
        target = args.dir / f"{rid}.md"
        target.write_text(render_rule_file(rid, GLOBAL, "blocks", "migrated from config.json", text), encoding="utf-8")
        print(target)
        created += 1
    brownfield.pop("rules", None)
    config["brownfield"] = brownfield
    Path(args.config).write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"migrated {created} rules as global (scope: *); narrow each scope, then run rules_lint", file=sys.stderr)
    return 0


def cmd_lint(args, rules):
    errors, warnings = [], []
    files = git_lines(args.repo, "ls-files", "--cached", "--others", "--exclude-standard")
    for rule in rules:
        if rule.legacy:
            continue
        where = rule.path.name
        if not rule.statement:
            errors.append(f"{where}: no rule statement (first paragraph of the body)")
        if rule.severity not in SEVERITIES:
            errors.append(f"{where}: severity '{rule.severity}' is not one of {', '.join(SEVERITIES)}")
        if rule.id != rule.path.stem:
            warnings.append(f"{where}: id '{rule.id}' differs from the file name")
        if rule.check.strip() == "ast-grep" and not rule.ast_rule.is_file():
            errors.append(f"{where}: check is ast-grep but {rule.ast_rule.name} is missing")
        if files and not rule.is_global:
            for scope in rule.scopes:
                if not any(scope_hits(scope, p) for p in files):
                    warnings.append(f"{where}: scope '{scope}' matches no file in the repo (stale rule?)")
    legacy = [r for r in rules if r.legacy]
    if legacy:
        warnings.append(f"{len(legacy)} rules still in config.json brownfield.rules: run rules_migrate")
    global_count = sum(1 for r in rules if r.is_global)
    if global_count > GLOBAL_BUDGET:
        warnings.append(
            f"{global_count} global rules (budget {GLOBAL_BUDGET}): narrow scopes, "
            "or move repo-wide conventions to AGENTS.md"
        )
    for a, b, score in similar_pairs(rules):
        warnings.append(f"`{a.id}` and `{b.id}` look alike ({score:.0%}): merge them")
    for line in errors:
        print(f"error: {line}")
    for line in warnings:
        print(f"warning: {line}")
    scoped = sum(1 for r in rules if not r.is_global)
    checked = sum(1 for r in rules if r.check)
    print(
        f"{len(rules)} rules: {global_count} global, {scoped} scoped, {checked} checked; "
        f"{len(errors)} errors, {len(warnings)} warnings"
    )
    return 1 if errors else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="spec-flow scoped rules")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--dir", required=True, type=Path)
    parser.add_argument("--base", default="main")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list")
    match = sub.add_parser("match")
    match.add_argument("paths", nargs="*")
    match.add_argument("--stdin", action="store_true")
    add = sub.add_parser("add")
    add.add_argument("id")
    add.add_argument("--scope", default=GLOBAL)
    add.add_argument("--severity", default="blocks")
    add.add_argument("--source", default="manual")
    sub.add_parser("migrate")
    sub.add_parser("lint")
    check = sub.add_parser("check")
    check.add_argument("paths", nargs="*")

    args = parser.parse_args(argv)
    rules = load_rules(args.dir, load_config(args.config))
    handlers = {
        "list": cmd_list,
        "match": cmd_match,
        "add": cmd_add,
        "migrate": cmd_migrate,
        "lint": cmd_lint,
        "check": cmd_check,
    }
    return handlers[args.command](args, rules)


if __name__ == "__main__":
    sys.exit(main())
