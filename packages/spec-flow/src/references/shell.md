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
| `spec_check` | Verifies `.spec-flow/config.json` and `board.md` exist. |
| `resolve_model <role> [provider] [level] [format]` | Resolves tier & provider model via `scripts/resolve_model.py`. |
| `open_ticket <title> [id] [level] [rigor] [buildMode] [mode]` | Allocates ID (unless given) and scaffolds `tickets/<ID>-<slug>/`. |
| `resolve_spec [ID]` | Resolves ticket by ID or single open ticket on `$BRANCH`. |
| `note <actor>` | Returns path to `notes/0N-<actor>.md`. |
| `open_note <actor> <hard\|balanced\|none> <title>` | Creates actor note if absent. |
| `set_section <file> <Section> <body_file>` | Replaces `## <Section>` body from file content. |
| `section_line <file> <Section> <text>` | Appends dated line `- YYYY-MM-DD HH:MM — <text>` to `## <Section>`. |
| `note_log <note> <msg>` | Appends dated log entry to note's `## Log`. |
| `bump <step> <status> <msg>` | Updates `spec.md` frontmatter, appends log, updates `summary.md` & `board.md`. |
| `set_level <light\|medium\|high> "<who>: <why>"` | Updates `level:` respecting owner floor protection. |
| `set_rigor <pragmatic\|standard\|strict>` | Updates `rigor:` in `spec.md`. |
| `set_build_mode <step-by-step\|autopilot>` | Updates `buildMode:` in `spec.md`. |
| `set_mode <session\|subagents>` | Updates `mode:` in `spec.md`. |
| `reopen <actor> <why>` | Appends `work started: <why>` to a finished actor note. |
| `next_actor` | Computes `NEXT` from `spec.md` and actor note logs. |
| `snap` | Writes a temporary git tree SHA (tracked + untracked, ignoring `.spec-flow/`) without touching the real index. |
| `render_brief [brief.json]` | Renders `brief.html` via `render_brief.py` and opens it on macOS/Linux unless `autoOpenBrief=false` or `SPEC_NO_OPEN=1`. |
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

## Zsh & macOS Portability Rules
- Never name a local variable `status` (read-only in zsh).
- Never use `case` inside `$(...)` or unquoted globs.
- Never use `sed -i` (use `awk`/temp file + `mv`).
- Pass section bodies via quoted heredoc temp files (`cat > "$t" <<'EOF'`), never raw shell strings.
