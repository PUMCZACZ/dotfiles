# Shell Contract — `scripts/flow.sh`

Source `flow.sh` at the start of every Bash/Zsh block (shell variables do not persist across tool calls):

```bash
FLOW=$(git rev-parse --show-toplevel 2>/dev/null)/.spec-flow/skill/scripts/flow.sh
[ -f "$FLOW" ] || FLOW=~/.agents/skills/spec-flow/scripts/flow.sh
[ -f "$FLOW" ] || FLOW=~/.claude/skills/spec-flow/scripts/flow.sh
. "$FLOW"
```

## Exported Variables (after sourcing & `resolve_spec`)
`SKILL_DIR`, `REPO`, `REPO_NAME`, `SPEC_DIR`, `CONFIG`, `BOARD`, `TICKETS_DIR`, `ADR_DIR`, `BRANCH`, `NOW`, `TODAY`.
After `resolve_spec` / `open_ticket`: `ID`, `TITLE`, `NAME`, `TDIR`, `SPEC`, `MODE`, `LEVEL`, `RIGOR`, `BUILD_MODE`.

## Functions

| Function | Purpose |
|---|---|
| `ensure_gitignore` | Adds `.spec-flow/` to `$REPO/.git/info/exclude` (never touches tracked `.gitignore`). |
| `init_repo` | Creates `.spec-flow/`, `config.json`, `board.md`, `tickets/`, and calls `ensure_gitignore`. |
| `cfg_get <dot.path> [default]` | Reads a key from `.spec-flow/config.json` cleanly via Python. |
| `hook` | Prints `.spec-flow/config.json`. |
| `spec_version` | Installed spec-flow version (`VERSION`). |
| `spec_version_check` | Compares the installed skill with the workspace's `specFlowVersion`: fails with the update command when the skill is an older minor/major, notes pending migrations, stamps patch bumps. Run by `spec_check` / `resolve_spec`. |
| `spec_upgrade [--apply]` | Lists (dry run) or runs the workspace migrations between `specFlowVersion` and the installed version; owner todos for what it cannot change safely. |
| `spec_check` | Verifies `.spec-flow/config.json` and `board.md` exist. |
| `resolve_model <role> [provider] [level] [format] [size] [task pin] [task effort]` | Resolves tier, model, effort and `MODEL_SOURCE` (retry > task > pin > size > level) via `scripts/resolve_model.py` (`references/tasks.md`). |
| `open_ticket <title> [id] [level] [rigor] [buildMode] [mode]` | Allocates ID (unless given) and scaffolds `tickets/<ID>-<slug>/`. |
| `resolve_spec [ID]` | Resolves ticket by ID or single open ticket on `$BRANCH`. |
| `note <actor>` | Returns path to `notes/0N-<actor>.md`. |
| `open_note <actor> <hard\|balanced\|none> <title>` | Creates actor note if absent. |
| `set_section <file> <Section> <body_file>` | Replaces `## <Section>` body from file content. |
| `section_line <file> <Section> <text>` | Appends dated line `- YYYY-MM-DD HH:MM — <text>` to `## <Section>`. |
| `note_log <note> <msg>` | Appends dated log entry to note's `## Log`. |
| `advance <state> [--dry-run] [--note T] [--reason T] [--quiet]` | Moves the ticket through the workflow via `specflow` (`references/workflow.md`): runs the transition's checks, moves only when all pass, prints the next step's brief; exit 1 with `Fix:` lines when refused. The current state resumes it; an earlier state needs `--reason`. |
| `spec_status` / `spec_prompt` | State, owner approvals and what each next move still needs / the brief for the current state. |
| `spec_block <reason>` / `spec_adopt --reason T` | Park the ticket for the owner / accept a state changed outside the engine. |
| `approve <gate> <owner's words>` / `approve <gate> --revoke` | Records the owner's approval with their words (`T<n>`, `AC<n>`, `tests`, `gate:<place>`, `entry-light`). |
| `prove [<AC> <test id...>]` | Links an acceptance criterion to the tests that prove it; no args lists every criterion and its proof. |
| `specflow_bin` | Path of the engine binary (`$SPECFLOW_BIN`, the skill's `bin/specflow`, or `PATH`). |
| `bump <step> <status> <msg>` | Raw state write without checks (warns once the engine tracks the ticket). Not for actors: use `advance`. |
| `set_level <light\|medium\|high> "<who>: <why>"` | Updates `level:` respecting owner floor protection. |
| `set_rigor <pragmatic\|standard\|strict>` | Updates `rigor:` in `spec.md`. |
| `set_build_mode <step-by-step\|autopilot>` | Updates `buildMode:` in `spec.md`. |
| `set_mode <session\|subagents>` | Updates `mode:` in `spec.md`. |
| `reopen <actor> <why>` | Appends `work started: <why>` to a finished actor note. |
| `next_actor` | Computes `NEXT` from `spec.md` and actor note logs. |
| `snap` | Writes a temporary git tree SHA (tracked + untracked, ignoring `.spec-flow/`) without touching the real index. |
| `render_brief [brief.json]` | Renders `brief.html` from the template in `<skill>/brief/` (repo overrides in `.spec-flow/brief/`); prints the path, lint warnings (too much text) on stderr. Does not open anything. |
| `brief_wait [--push auto\|rex\|tmux] [--timeout S] [--agent NAME]` | Serves `brief.html` on `127.0.0.1` (random port + token), opens it unless `autoOpenBrief=false` or `SPEC_NO_OPEN=1`, and blocks until the owner clicks **Wyślij do agenta**; writes `answers.md`/`answers.json`, prints the answers and `ANSWERS_FILE=` on stdout (`BRIEF_URL=` on stderr). Exit 2 on timeout (default 4h). |
| `brief_answers [--consume]` | Prints pending answers (`answers.md` newer than `brief.html`), exit 1 when none; `--consume` archives them as `answers.applied.md` after they are recorded. |
| `board_init` / `board_sync` / `board_show` | Manages `.spec-flow/board.md`. |
| `rules_dir` | Prints the rules directory (`paths.rulesDir` or `.spec-flow/rules`). |
| `rules_list` | One digest line per rule (global first). |
| `rules_for [paths...]` | Digest of rules whose `scope` matches the paths; no paths = files changed vs `baseBranch`. |
| `pin_rules [paths...]` | Writes `rules_for` output into `## Rules` of `$SPEC`. |
| `rules_add <id> [scope] [blocks\|should] [source] < body` | Creates one rule file; refuses an existing id, warns on near-duplicates. |
| `rules_lint` | Validates rule files; warns on stale scopes, duplicates, global budget, legacy rules. |
| `rules_migrate` | Moves `config.json` `brownfield.rules` into rule files (`scope: *`). |
| `rules_check [paths...]` | Runs each rule's `check:` (shell or ast-grep) on the files in its scope; exit 1 on a failed `blocks` rule. |
| `feature_map_path` | Prints the feature map path (`paths.featureMap` or `.spec-flow/feature-map.md`). |
| `feature_map_sync` | Regenerates the Entry points block of the feature map with ast-grep; keeps the Features part. |
| `feature_map_check` | Warns on paths under Features that no longer exist; lists entry-point files no feature names. |
| `decisions_path` | Prints the ledger path (`paths.decisions` or `.spec-flow/decisions.jsonl`). |
| `decision_find [terms...] [--path P]` | Ledger answers matching the words or the path's scope, best first; exit 1 when none. |
| `decision_add <question> <pick> [why] [agent\|owner] [scope globs...]` | Records a settled decision for `$ID`; prints its `D-n`. |
| `decision_ask <question> [options...]` | Records an open question for the owner (reuses an identical open one); prints its `D-n`. |
| `decision_answer <D-n> <pick> [why] [source]` | Settles an open question (default source `owner`). |
| `decision_cite <where> <D-n...>` | Records that `$ID` relies on the decisions at `<where>` (e.g. `step 2`); fails on a superseded one. |
| `decision_refute <D-n> <why>` | Records that the decision itself caused a defect; puts it in the owner's queue. |
| `decision_confirm <D-n>` / `decision_supersede <D-old> <D-new>` | Owner keeps a decision (clears refutes) / replaces it. |
| `decision_review [--limit N]` | Owner queue: open questions, refuted decisions, cited agent decisions. |
| `decision_list [--open] [--all]` / `decision_show <D-n>` | Ledger digest / one decision with its cites and refutes. |
| `run_tests [single <filter>\|verify]` | Runs `commands.singleTest`/`commands.verify` on a `snap`ped tree, reads the JUnit report (`{junit}` placeholder or `commands.junitReport`) and records catches, rewritten tests, flaky flips, and the run itself (tree, exit code) in `telemetry/runs.jsonl` for the gate; returns the tests' exit code. |
| `telemetry_dir` | Prints the telemetry directory (`paths.telemetry` or `.spec-flow/telemetry`). |
| `test_catch <step> <test...>` / `test_flaky <test...>` | Manual records for runs outside `run_tests` (marked `manual`). |
| `test_rank [--limit N]` | Tests ranked by catches minus flaky weight. |
| `task_add <title> <S\|M\|L\|XL> [--needs T] [--decision D] [--waits D] [--proof path] [--goal text] [--model tier\|name] [--effort e] -- <files...>` | Creates `tasks/T<n>-<slug>.md` with goal, cited decisions, matching rules; prints `T<n>`; refreshes `## Plan`. |
| `task_list` / `task_path <T>` | Task checklist / path of one task file. |
| `task_ready` | Tasks whose `needs` are done and `waits` answered (`T<n>\t<size>\t<title>`); exit 1 and the blockers on stderr when none. |
| `task_set <T> <todo\|doing\|blocked\|done> [why]` | Updates status (refuses to start a blocked task), logs it, refreshes `## Plan`. |
| `task_plan` | Mirrors tasks into `## Plan` of `spec.md` between `<!-- tasks -->` markers. |
| `task_lint` | Unknown needs, cycles, ledger ids missing or superseded, too many files for the size, missing proof. |
| `task_model <T> [format]` | Developer model for the task: its `model:`/`effort:` pin, else role pin, else its size. |

## Zsh & macOS Portability Rules
- Never name a local variable `status` (read-only in zsh).
- Never use `case` inside `$(...)` or unquoted globs.
- Never use `sed -i` (use `awk`/temp file + `mv`).
- Pass section bodies via quoted heredoc temp files (`cat > "$t" <<'EOF'`), never raw shell strings.
