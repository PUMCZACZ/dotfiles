#!/usr/bin/env python3
"""spec-flow versions: check the installed skill against a repo workspace, and migrate workspaces.

The installed version is `VERSION` next to SKILL.md. A workspace records the
version that last created or migrated it in `.spec-flow/config.json`
(`specFlowVersion`; missing means 2.0.0, the last version without it).

- installed older than the workspace: this agent lacks what the workspace
  uses (tasks, ledger...). `check` fails until the skill is updated.
- installed newer than the workspace: migrations are pending. `check` says so;
  `upgrade` lists them and `upgrade --apply` runs them in order.

Each migration is idempotent and only touches `.spec-flow/`. Changes it cannot
make safely (a runner it does not recognise) come back as todo lines for the
owner.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rules  # noqa: E402

BASELINE = "2.0.0"
UPDATE_HINT = "update spec-flow: cd ~/Projects/dotfiles && git pull && ./scripts/install-spec-flow.sh"
SOURCE_VERSION = Path.home() / "Projects" / "dotfiles" / "packages" / "spec-flow" / "src" / "VERSION"


def parse(version):
    m = re.match(r"^\s*(\d+)\.(\d+)\.(\d+)", version or "")
    if not m:
        raise SystemExit(f"not a version: {version!r}")
    return tuple(int(x) for x in m.groups())


def installed_version(skill_dir):
    path = skill_dir / "VERSION"
    if not path.is_file():
        raise SystemExit(f"missing {path}: broken spec-flow install")
    return path.read_text(encoding="utf-8").strip()


def load_config(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def save_config(path, config):
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# --- migrations -------------------------------------------------------------
# Each returns (done, todo): lists of one-line messages. With apply=False it only reports.

JUNIT_FLAGS = [
    (re.compile(r"(\bpytest\b)"), r"\1 --junitxml={junit}"),
    (re.compile(r"(\bphpunit\b|\bartisan test\b|\bpest\b)"), r"\1 --log-junit {junit}"),
    (re.compile(r"(\bvitest(?: run)?\b)"), r"\1 --reporter=default --reporter=junit --outputFile={junit}"),
    (re.compile(r"(\bgotestsum\b)"), r"\1 --junitfile {junit}"),
]


def junit_command(cmd):
    for pattern, repl in JUNIT_FLAGS:
        if pattern.search(cmd):
            return pattern.sub(repl, cmd, count=1)
    return None


def migrate_2_1(ctx, apply):
    done, todo = [], []
    config = ctx["config"]
    legacy = (config.get("brownfield") or {}).get("rules") or []
    if legacy:
        done.append(f"move {len(legacy)} config.json brownfield.rules into .spec-flow/rules/ (rules_migrate)")
        if apply:
            rules.main(["--repo", str(ctx["repo"]), "--config", str(ctx["config_path"]),
                        "--dir", str(ctx["rules_dir"]), "migrate"])
            ctx["config"] = config = load_config(ctx["config_path"])
    commands = config.get("commands") or {}
    if not commands.get("junitReport"):
        for key in ("singleTest", "verify"):
            cmd = commands.get(key) or ""
            if not cmd or "{junit}" in cmd:
                continue
            new = junit_command(cmd)
            if new:
                done.append(f"commands.{key}: {cmd!r} -> {new!r} (test telemetry via run_tests)")
                commands[key] = new
            else:
                todo.append(f"commands.{key} ({cmd!r}): add the runner's JUnit flag with {{junit}} or set commands.junitReport, or run_tests records nothing")
    if not commands.get("singleTest") and not commands.get("verify"):
        todo.append("commands.singleTest / commands.verify are empty: run_tests cannot run tests here")
    config["commands"] = commands
    return done, todo


MIGRATIONS = [("2.1.0", migrate_2_1)]


# --- commands ---------------------------------------------------------------

def context(args):
    config = load_config(args.config)
    if config is None:
        return None
    return {
        "repo": args.repo,
        "config_path": args.config,
        "config": config,
        "rules_dir": args.rules_dir,
    }


def source_newer(installed, source):
    """The dotfiles checkout on this machine has a newer spec-flow than the one installed."""
    if not source or not source.is_file():
        return ""
    try:
        version = source.read_text(encoding="utf-8").strip()
        return version if parse(version) > parse(installed) else ""
    except SystemExit:
        return ""


def cmd_check(args):
    installed = installed_version(args.skill)
    newer = source_newer(installed, args.source)
    if newer:
        print(f"warning: dotfiles have spec-flow {newer}, installed is {installed}: run ./scripts/install-spec-flow.sh", file=sys.stderr)
    config = load_config(args.config)
    if config is None:
        print(f"spec-flow {installed}: no workspace here")
        return 0
    workspace = config.get("specFlowVersion", BASELINE)
    if parse(installed) < parse(workspace):
        level = "error" if parse(installed)[:2] < parse(workspace)[:2] else "warning"
        print(f"{level}: this repo's .spec-flow was last upgraded by spec-flow {workspace}, but the installed skill is {installed}.", file=sys.stderr)
        print(f"  {UPDATE_HINT}", file=sys.stderr)
        return 1 if level == "error" else 0
    pending = [v for v, _ in MIGRATIONS if parse(workspace) < parse(v) <= parse(installed)]
    if pending:
        print(f"note: .spec-flow is at {workspace}, spec-flow is {installed}; migrations pending ({', '.join(pending)}): run spec_upgrade", file=sys.stderr)
    elif parse(workspace) < parse(installed) and args.stamp:
        config["specFlowVersion"] = installed
        save_config(args.config, config)
    return 0


def cmd_upgrade(args):
    installed = installed_version(args.skill)
    ctx = context(args)
    if ctx is None:
        print("no .spec-flow/config.json here: nothing to upgrade (init_repo creates one at the current version)")
        return 0
    workspace = ctx["config"].get("specFlowVersion", BASELINE)
    if parse(installed) < parse(workspace):
        print(f"error: workspace is {workspace}, installed spec-flow is {installed}; {UPDATE_HINT}", file=sys.stderr)
        return 1
    steps = [(v, fn) for v, fn in MIGRATIONS if parse(workspace) < parse(v) <= parse(installed)]
    verb = "applied" if args.apply else "would apply"
    print(f"spec-flow {installed}, workspace {workspace}: {len(steps)} migrations")
    todos = []
    for version, fn in steps:
        done, todo = fn(ctx, args.apply)
        print(f"## {version}")
        for line in done:
            print(f"- {verb}: {line}")
        for line in todo:
            print(f"- todo (owner): {line}")
        todos += todo
    if args.apply:
        ctx["config"]["specFlowVersion"] = installed
        save_config(args.config, ctx["config"])
        print(f"workspace now at {installed}")
    elif steps or parse(workspace) < parse(installed):
        print("dry run: spec_upgrade --apply to write")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="spec-flow versions and workspace migrations")
    parser.add_argument("--skill", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--rules-dir", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=SOURCE_VERSION, help="VERSION of the spec-flow source checkout on this machine")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("--stamp", action="store_true", help="record the installed version when no migration is pending")
    upgrade = sub.add_parser("upgrade")
    upgrade.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    return cmd_check(args) if args.command == "check" else cmd_upgrade(args)


if __name__ == "__main__":
    sys.exit(main())
