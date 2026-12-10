---
description: Initialize .spec-flow/ workspace + config.json + .git/info/exclude, sync local board.md from tickets, show current board state, or manage scoped rules.
argument-hint: "[init|sync|show|map|upgrade|decisions [review|open|list]|tests|rules [list|lint|check|migrate]]"
---

# /spec-board `[init|sync|show|map|upgrade|decisions [review|open|list]|tests|rules [list|lint|check|migrate]]`

Manages the repository-local `.spec-flow/` workspace (`.spec-flow/config.json`, `.spec-flow/board.md`, and `.git/info/exclude`). Default subcommand: `show`.

## Steps

Source `flow.sh` first:
```bash
FLOW=$(git rev-parse --show-toplevel 2>/dev/null)/.spec-flow/skill/scripts/flow.sh
[ -f "$FLOW" ] || FLOW=~/.agents/skills/spec-flow/scripts/flow.sh
[ -f "$FLOW" ] || FLOW=~/.claude/skills/spec-flow/scripts/flow.sh
. "$FLOW"
```

### `init` — scaffold `.spec-flow/` and detect repo configuration
1. Run `init_repo` (creates `.spec-flow/config.json`, `.spec-flow/board.md`, `.spec-flow/tickets/`, and ensures `.spec-flow/` is in `.git/info/exclude`).
2. Inspect the repository briefly (e.g., `composer.json`, `package.json`, `pyproject.toml`, `Cargo.toml`, `AGENTS.md`, `CLAUDE.md`) to auto-populate `.spec-flow/config.json`:
   - `commands.singleTest`, `commands.verify`, `commands.lint` (e.g., `php artisan test --log-junit {junit}`, `./vendor/bin/pint --test`, `pytest --junitxml={junit}`). Test commands carry the `{junit}` placeholder so `run_tests` can record telemetry (`references/decisions.md`); try the command once to confirm the runner writes the report.
   - `paths.guardrails` (existing `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`).
   - `brownfield.enabled`: set `true` if this is an established/legacy codebase, and ask the owner 1–2 short questions only if test commands or prefix are unclear.
   - Rules: if the owner names conventions, write each as its own file with the narrowest scope (`rules_add <id> <scope> blocks init < body`, see `references/rules.md`). Never put rules in `config.json`. If `config.json` still has `brownfield.rules`, offer `rules_migrate`.
3. Run `feature_map_sync` to create the feature map with generated entry points (`references/feature-map.md`); if no preset matches the stack, offer one repo rule in `.spec-flow/entrypoints/`.
4. Confirm `.spec-flow/config.json` path, detected commands, and verify `git status --porcelain` shows `.spec-flow/` is ignored.

### `sync` — rebuild `.spec-flow/board.md`
Run `board_sync` and print the summary counts per column.

### `show` — print board
Run `board_sync >/dev/null 2>&1 || true` and `board_show`, highlighting any `blocked` tickets and what they are waiting on, plus the count of open questions in the ledger (`decision_list --open`).

### `map` — feature map
Run `feature_map_sync` and `feature_map_check`. For entry-point files that no Features section names, propose short sections (`user sees` / `entry` / `tests`) grouped by feature, and write only what the owner approves.

### `upgrade` — migrate this workspace to the installed spec-flow
1. Print `spec_version` and the workspace's `specFlowVersion` (`cfg_get specFlowVersion 2.0.0`), and the `CHANGELOG.md` sections between them (`$SKILL_DIR/CHANGELOG.md`).
2. Run `spec_upgrade` (dry run) and show it. On owner approval run `spec_upgrade --apply`, then resolve each `todo (owner)` line with the owner (e.g. the JUnit flag for a runner the migration does not know) and finish with `rules_lint`.

### `decisions [review|open|list]` — decision ledger (default `review`)
- `review`: run `decision_review` and walk the owner through it top-down: answer open questions (`decision_answer`), confirm (`decision_confirm`) or replace (`decision_add` + `decision_supersede`) the rest. Record only what the owner says.
- `open`: `decision_list --open`. `list`: `decision_list`; `decision_show D-n` for cites and refutes.

### `tests` — test telemetry
Run `test_rank`. Point out the top tests (keep, run first) and tests with flaky marks (owner decides: fix or remove).

### `rules [list|lint|check|migrate]` — manage scoped rules (default `list`)
- `list`: run `rules_list` and show the counts (global vs scoped, checked).
- `check`: run `rules_check` (changed files) or `rules_check <paths>`; for rules without a check, propose a `check:` (grep or ast-grep pattern, tried on the repo first) where the mistake is mechanical.
- `lint`: run `rules_lint`; for each warning, propose a concrete fix (narrow scope, merge duplicates, delete stale rule, move to `AGENTS.md`) and apply only what the owner approves.
- `migrate`: run `rules_migrate`, then propose a narrow `scope` for every migrated rule from the paths it talks about (check them with `git ls-files`), apply the approved scopes in the rule files, and finish with `rules_lint`.
