# spec-flow — local-first shell contract (bash and zsh compatible).
# Source at the top of every command block:
#   FLOW=$(git rev-parse --show-toplevel 2>/dev/null)/.spec-flow/skill/scripts/flow.sh
#   [ -f "$FLOW" ] || FLOW=~/.agents/skills/spec-flow/scripts/flow.sh
#   [ -f "$FLOW" ] || FLOW=~/.claude/skills/spec-flow/scripts/flow.sh
#   . "$FLOW"

if [ -n "${BASH_VERSION:-}" ]; then
  _FLOW_SELF="${BASH_SOURCE[0]}"
elif [ -n "${ZSH_VERSION:-}" ]; then
  eval '_FLOW_SELF="${(%):-%x}"'
else
  _FLOW_SELF="$0"
fi

SKILL_DIR="${SPEC_FLOW_SKILL_DIR:-$(cd "$(dirname "$_FLOW_SELF")/.." && pwd)}"
REPO=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
REPO_NAME=$(basename "$REPO")
SPEC_DIR="${SPEC_FLOW_DIR:-$REPO/.spec-flow}"
CONFIG="$SPEC_DIR/config.json"
BOARD="$SPEC_DIR/board.md"
TICKETS_DIR="$SPEC_DIR/tickets"
ADR_DIR="${SPEC_ADR_DIR:-$REPO/docs/ADR}"
BRANCH=$(git -C "$REPO" branch --show-current 2>/dev/null || echo '-')
BTAG=$(printf '%s' "$BRANCH" | tr '/' '-')
NOW=$(date '+%Y-%m-%d %H:%M')
TODAY=$(date '+%Y-%m-%d')

# --- repo exclusion & config --------------------------------------------------

ensure_gitignore() {
  local git_dir exclude_file
  git_dir=$(git -C "$REPO" rev-parse --git-dir 2>/dev/null || true)
  [ -n "$git_dir" ] || return 0
  case "$git_dir" in
    /*) ;;
    *) git_dir="$REPO/$git_dir" ;;
  esac
  exclude_file="$git_dir/info/exclude"
  mkdir -p "$(dirname "$exclude_file")"
  touch "$exclude_file"
  grep -qxF '.spec-flow/' "$exclude_file" 2>/dev/null || printf '\n.spec-flow/\n' >> "$exclude_file"
}

init_repo() {
  local prefix
  mkdir -p "$SPEC_DIR" "$TICKETS_DIR"
  ensure_gitignore
  if [ ! -f "$CONFIG" ]; then
    prefix=$(printf '%s' "$REPO_NAME" | tr -cd '[:alnum:]' | cut -c1-3 | tr '[:lower:]' '[:upper:]')
    [ -n "$prefix" ] || prefix="PRJ"
    cat > "$CONFIG" <<EOF
{
  "specFlowVersion": "$(spec_version)",
  "idPrefix": "$prefix",
  "baseBranch": "main",
  "provider": "auto",
  "defaults": {
    "level": "medium",
    "rigor": "pragmatic",
    "buildMode": "step-by-step",
    "executionMode": "session",
    "autoOpenBrief": true,
    "briefPush": "none",
    "autoCommit": false,
    "autoPush": false
  },
  "paths": {
    "adrDir": "docs/ADR",
    "guardrails": ["AGENTS.md", "CLAUDE.md"]
  },
  "brownfield": {
    "enabled": false
  },
  "commands": {
    "singleTest": "",
    "verify": "",
    "lint": ""
  },
  "gatePlaces": [
    { "name": "local", "ownerStart": false, "description": "Local test suite and runtime check" }
  ],
  "modelsOverride": {}
}
EOF
  fi
  if [ ! -f "$BOARD" ]; then
    board_init >/dev/null
  fi
}

cfg_get() { # $1 = dot.path, $2 = default
  python3 - "$CONFIG" "$1" "${2:-}" <<'PY'
import json, sys
cfg_path, key_path, default = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    with open(cfg_path, "r", encoding="utf-8") as fh:
        cur = json.load(fh)
    for part in key_path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            print(default)
            sys.exit(0)
    if cur is None:
        print(default)
    elif isinstance(cur, bool):
        print("true" if cur else "false")
    elif isinstance(cur, (list, dict)):
        print(json.dumps(cur))
    else:
        print(cur)
except Exception:
    print(default)
PY
}

hook() {
  if [ -f "$CONFIG" ]; then
    cat "$CONFIG"
  else
    echo "{}"
  fi
}

spec_check() {
  if [ -f "$CONFIG" ] && [ -f "$BOARD" ]; then
    spec_version_check
    return
  fi
  echo "Workspace not initialized (.spec-flow/config.json or board.md missing). Run init_repo or /spec-board init." >&2
  return 1
}

# --- versions: installed skill vs this repo's workspace ------------------------

spec_version() { printf '%s\n' "$(tr -d '[:space:]' < "$SKILL_DIR/VERSION")"; }

_flow_upgrade() {
  if [ -n "${SPEC_FLOW_SOURCE_VERSION:-}" ]; then
    set -- --source "$SPEC_FLOW_SOURCE_VERSION" "$@"
  fi
  python3 "$SKILL_DIR/scripts/upgrade.py" --skill "$SKILL_DIR" --repo "$REPO" --config "$CONFIG" \
    --rules-dir "$(rules_dir)" "$@"
}

spec_version_check() { _flow_upgrade check --stamp; }  # fails when the installed skill is older than the workspace
spec_upgrade() { _flow_upgrade upgrade "$@"; }        # dry run; --apply runs pending workspace migrations

resolve_model() { # $1 = role, $2 = provider, $3 = level, $4 = format (json|env|text), $5 = task size (S|M|L|XL), $6 = task pin (tier or model), $7 = task effort
  local role="$1" prov="${2:-}" lvl="${3:-}" fmt="${4:-text}" size="${5:-}" tier="${6:-}" effort="${7:-}"
  if [ -z "$prov" ]; then
    prov=$(cfg_get "provider" "auto")
  fi
  if [ -z "$lvl" ]; then
    lvl="${LEVEL:-$(cfg_get "defaults.level" "medium")}"
  fi
  python3 "$SKILL_DIR/scripts/resolve_model.py" \
    --role "$role" \
    --provider "$prov" \
    --level "$lvl" \
    --repo-config "$CONFIG" \
    --size "$size" \
    --tier "$tier" \
    --effort "$effort" \
    --format "$fmt"
}

# --- tickets, notes, sections ------------------------------------------------

local_read() { # $1 = file path, $2 = marker (ERE)
  [ -n "$1" ] && [ -f "$1" ] || { echo "missing file: $1" >&2; return 1; }
  grep -qE -- "$2" "$1" || { echo "file $1 lacks expected marker '$2'" >&2; return 1; }
  cat "$1"
}

note() { # $1 = actor -> path inside ticket's notes/
  [ -n "${TDIR:-}" ] || { echo "no ticket directory: run resolve_spec first" >&2; return 1; }
  local n=""
  case "$1" in
    analyst)    n="01-analyst" ;;
    researcher) n="02-researcher" ;;
    architect)  n="03-architect" ;;
    developer)  n="04-developer" ;;
    qa)         n="05-qa" ;;
    *) echo "unknown actor: $1" >&2; return 1 ;;
  esac
  printf '%s/notes/%s.md' "$TDIR" "$n"
}

open_note() { # $1 = actor, $2 = hard|balanced|none, $3 = title
  local p c
  p=$(note "$1") || return 1
  mkdir -p "$(dirname "$p")"
  if [ -f "$p" ] && grep -q '^actor: ' "$p"; then
    return 0
  fi
  c=$'## Critique\n\n'
  [ "$2" = "none" ] && c=""
  cat > "$p" <<EOF
---
ticket: $ID
actor: $1
critic: $2
---

# $3

## Work

## Clarify

${c}## Feedback

## Log
- $NOW — opened
EOF
}

note_log() { # $1 = note path, $2 = message
  local_read "$1" '^## Log$' >/dev/null || return 1
  printf -- '- %s — %s\n' "$NOW" "$2" >> "$1"
}

set_section() { # $1 = note/summary path, $2 = section name, $3 = file with body
  grep -q '[^[:space:]]' "$3" 2>/dev/null || { echo "body for $1 › $2 is blank: nothing written" >&2; return 1; }
  local tmp
  local_read "$1" "^## $2\$" >/dev/null || return 1
  tmp=$(mktemp)
  awk -v h="## $2" -v f="$3" '
    $0 == h { print; print ""; while ((getline l < f) > 0) print l; print ""; skip = 1; next }
    /^## /  { skip = 0 }
    !skip
  ' "$1" > "$tmp"
  mv "$tmp" "$1"
}

section_line() { # $1 = note path, $2 = section name, $3 = line text
  local tmp
  local_read "$1" "^## $2\$" >/dev/null || return 1
  tmp=$(mktemp)
  H="## $2" L="- $(date '+%Y-%m-%d %H:%M') — $3" awk '
    function add() { if (!items) print ""; print ENVIRON["L"] }
    $0 == ENVIRON["H"] { print; ins = 1; items = 0; blanks = 0; next }
    ins && /^## / { add(); print ""; ins = 0; print; next }
    ins && /^$/ { blanks++; next }
    ins { while (blanks > 0) { print ""; blanks-- } print; items++; next }
    { print }
    END { if (ins) add() }
  ' "$1" > "$tmp"
  mv "$tmp" "$1"
}

# --- frontmatter and state ---------------------------------------------------

_update_fm_field() { # $1 = file, $2 = key, $3 = value, $4 = insert_before_key (default branch)
  local file="$1" key="$2" val="$3" anchor="${4:-branch}" tmp
  tmp=$(mktemp)
  awk -v k="$key" -v v="$val" -v a="$anchor" '
    /^---$/ { fm++ }
    fm == 1 && $0 ~ ("^" k ": ") { $0 = k ": " v; seen = 1 }
    fm == 1 && !seen && $0 ~ ("^" a ": ") { print k ": " v; seen = 1 }
    { print }
  ' "$file" > "$tmp"
  mv "$tmp" "$file"
}

bump() { # $1 = step, $2 = spec_status, $3 = log line — raw write, no checks: actors use `advance`
  local tmp sum_file
  [ -n "${SPEC:-}" ] && [ -f "$SPEC" ] || { echo "bump: no active SPEC" >&2; return 1; }
  if [ -z "${SPEC_FLOW_ENGINE:-}" ] && [ -f "$TDIR/transitions.jsonl" ]; then
    echo "bump: writes the state past the engine; use advance <state> (the next advance refuses until adopt)" >&2
  fi
  _update_fm_field "$SPEC" "step" "$1"
  _update_fm_field "$SPEC" "status" "$2"
  _update_fm_field "$SPEC" "updated" "$TODAY"
  printf -- '- %s — %s\n' "$NOW" "$3" >> "$SPEC"

  sum_file="$TDIR/summary.md"
  if [ -f "$sum_file" ] && grep -q '^## Where it stands$' "$sum_file"; then
    tmp=$(mktemp)
    awk -v l="$1 · $2 — $3 ($NOW)" '
      /^## Where it stands$/ { print; print ""; print l; print ""; skip = 1; next }
      /^## / { skip = 0 }
      !skip
    ' "$sum_file" > "$tmp"
    mv "$tmp" "$sum_file"
  fi
  board_sync >/dev/null 2>&1 || true
}

set_mode() { # $1 = session|subagents
  [ -n "${SPEC:-}" ] && [ -f "$SPEC" ] || { echo "set_mode: no active SPEC" >&2; return 1; }
  _update_fm_field "$SPEC" "mode" "$1"
  MODE="$1"
}

set_build_mode() { # $1 = step-by-step|autopilot
  [ -n "${SPEC:-}" ] && [ -f "$SPEC" ] || { echo "set_build_mode: no active SPEC" >&2; return 1; }
  case "$1" in
    step-by-step|autopilot) ;;
    *) echo "unknown buildMode: $1 (use step-by-step or autopilot)" >&2; return 1 ;;
  esac
  _update_fm_field "$SPEC" "buildMode" "$1"
  BUILD_MODE="$1"
  printf -- '- %s — buildMode %s\n' "$NOW" "$1" >> "$SPEC"
}

set_rigor() { # $1 = pragmatic|standard|strict
  [ -n "${SPEC:-}" ] && [ -f "$SPEC" ] || { echo "set_rigor: no active SPEC" >&2; return 1; }
  case "$1" in
    pragmatic|standard|strict) ;;
    *) echo "unknown rigor: $1 (use pragmatic, standard, or strict)" >&2; return 1 ;;
  esac
  _update_fm_field "$SPEC" "rigor" "$1"
  RIGOR="$1"
  printf -- '- %s — rigor %s\n' "$NOW" "$1" >> "$SPEC"
}

level_rank() {
  case "$1" in
    light)  echo 1 ;;
    medium) echo 2 ;;
    high)   echo 3 ;;
    *)      echo 0 ;;
  esac
}

set_level() { # $1 = light|medium|high, $2 = "<who>: <why>"
  local r owner_floor who cur cur_step
  r=$(level_rank "$1")
  who="${2%%:*}"
  [ -n "${SPEC:-}" ] && [ -f "$SPEC" ] || { echo "set_level: no active SPEC" >&2; return 1; }
  [ "$r" != "0" ] || { echo "no such level: '$1' (light, medium, high)" >&2; return 1; }
  [ -n "${2:-}" ] || { echo "set_level wants '<who>: <why>'" >&2; return 1; }

  owner_floor=$(sed -nE 's/^- [0-9-]+ [0-9:]+ — level (light|medium|high) — owner.*/\1/p' "$SPEC" | tail -1)
  if [ "$who" != "owner" ] && [ -n "$owner_floor" ] && [ "$r" -lt "$(level_rank "$owner_floor")" ]; then
    echo "owner set level $owner_floor: $who may raise it, only owner lowers it" >&2
    return 1
  fi

  cur=$(sed -n 's/^level: *//p' "$SPEC" | head -1)
  cur_step=$(sed -n 's/^step: *//p' "$SPEC" | head -1)
  if [ "$who" != "owner" ] && [ "$r" -lt "$(level_rank "${cur:-medium}")" ]; then
    case "$cur_step" in
      developer|qa|done)
        echo "build has started ($cur_step): only owner lowers level now" >&2
        return 1
        ;;
    esac
  fi

  _update_fm_field "$SPEC" "level" "$1"
  printf -- '- %s — level %s — %s\n' "$NOW" "$1" "$2" >> "$SPEC"
  LEVEL="$1"
}

# --- rules: one Markdown file per rule, loaded by path scope ------------------

rules_dir() {
  local d
  d=$(cfg_get "paths.rulesDir" "")
  [ -n "$d" ] || d="$SPEC_DIR/rules"
  case "$d" in
    /*) ;;
    *) d="$REPO/$d" ;;
  esac
  printf '%s\n' "$d"
}

_flow_rules() {
  python3 "$SKILL_DIR/scripts/rules.py" \
    --repo "$REPO" \
    --config "$CONFIG" \
    --dir "$(rules_dir)" \
    --base "$(cfg_get "baseBranch" "main")" \
    "$@"
}

rules_list()    { _flow_rules list; }
rules_for()     { _flow_rules match "$@"; }  # $@ = paths the work touches; none = changed files vs baseBranch
rules_lint()    { _flow_rules lint; }
rules_migrate() { _flow_rules migrate; }
rules_check()   { _flow_rules check "$@"; }  # runs each rule's check: on $@ (none = changed files); exit 1 on a failed `blocks` rule

rules_add() { # $1 = id, $2 = scope (default *), $3 = blocks|should, $4 = source; rule body on stdin
  [ -n "${1:-}" ] || { echo "rules_add wants <id> [scope] [severity] [source] < body" >&2; return 1; }
  _flow_rules add "$1" --scope "${2:-*}" --severity "${3:-blocks}" --source "${4:-${ID:-manual}}"
}

pin_rules() { # $@ = paths the ticket touches; writes the matching rules into spec.md ## Rules
  [ -n "${SPEC:-}" ] && [ -f "$SPEC" ] || { echo "pin_rules: no active SPEC" >&2; return 1; }
  local body tmp
  body=$(mktemp)
  rules_for "$@" > "$body" || { rm -f "$body"; return 1; }
  if ! grep -q '^## Rules$' "$SPEC"; then
    tmp=$(mktemp)
    awk '
      /^## Summary$/ && !done { print "## Rules"; print ""; done = 1 }
      { print }
      END { if (!done) { print ""; print "## Rules" } }
    ' "$SPEC" > "$tmp"
    mv "$tmp" "$SPEC"
  fi
  set_section "$SPEC" Rules "$body"
  rm -f "$body"
  sed -n '/^## Rules$/,/^## /p' "$SPEC" | grep '^- '
}

# --- feature map: what a user can do, and where it lives in code --------------

feature_map_path() {
  local f
  f=$(cfg_get "paths.featureMap" "")
  [ -n "$f" ] || f="$SPEC_DIR/feature-map.md"
  case "$f" in
    /*) ;;
    *) f="$REPO/$f" ;;
  esac
  printf '%s\n' "$f"
}

_flow_feature_map() {
  python3 "$SKILL_DIR/scripts/feature_map.py" \
    --repo "$REPO" \
    --config "$CONFIG" \
    --spec-dir "$SPEC_DIR" \
    --skill "$SKILL_DIR" \
    --map "$(feature_map_path)" \
    "$@"
}

feature_map_sync()  { _flow_feature_map sync; }   # regenerates the Entry points block with ast-grep
feature_map_check() { _flow_feature_map check; }  # stale paths under Features, entry points no feature names

# --- decision ledger: one id per choice, cited by steps, escalated when missing -

decisions_path() {
  local f
  f=$(cfg_get "paths.decisions" "")
  [ -n "$f" ] || f="$SPEC_DIR/decisions.jsonl"
  case "$f" in
    /*) ;;
    *) f="$REPO/$f" ;;
  esac
  printf '%s\n' "$f"
}

_flow_decisions() { python3 "$SKILL_DIR/scripts/decisions.py" --file "$(decisions_path)" "$@"; }

decision_find()   { _flow_decisions find "$@"; }    # [terms...] [--path P]: decided answers first; exit 1 = no answer
decision_add() { # $1 = question, $2 = pick, $3 = why, $4 = source (agent|owner), rest = scope globs
  local q="$1" p="$2" w="${3:-}" src="${4:-agent}"
  [ "$#" -ge 4 ] && shift 4 || shift "$#"
  _flow_decisions add --question "$q" --pick "$p" --why "$w" --source "$src" --ticket "${ID:-}" -- "$@"
}
decision_ask() { # $1 = question, rest = options; records an open question for the owner, prints its id
  local q="$1"
  shift
  _flow_decisions ask --question "$q" --ticket "${ID:-}" -- "$@"
}
decision_answer() { _flow_decisions answer "$1" --pick "$2" --why "${3:-}" --source "${4:-owner}"; }
decision_cite()   { local w="$1"; shift; _flow_decisions cite "$@" --ticket "${ID:-}" --where "$w"; }  # $1 = where (step N), rest = D-ids
decision_refute() { _flow_decisions refute "$1" --why "$2" --ticket "${ID:-}"; }
decision_confirm()   { _flow_decisions confirm "$1"; }
decision_supersede() { _flow_decisions supersede "$1" --by "$2"; }
decision_review() { _flow_decisions review "$@"; }  # owner's queue: open, refuted, agent decisions others rely on
decision_list()   { _flow_decisions list "$@"; }
decision_show()   { _flow_decisions show "$1"; }

# --- tasks: each plan step as a small file a fresh agent can finish -----------

_flow_tasks() {
  [ -n "${TDIR:-}" ] || { echo "no ticket directory: run resolve_spec first" >&2; return 1; }
  python3 "$SKILL_DIR/scripts/tasks.py" --tdir "$TDIR" --spec "$SPEC" --ledger "$(decisions_path)" \
    --rules-dir "$(rules_dir)" --config "$CONFIG" "$@"
}

task_add() { # $1 = title, $2 = size (S|M|L|XL), then [--needs T1] [--decision D-3] [--waits D-4] [--proof path] [--goal text] -- files...
  local title="$1" size="$2" out
  shift 2
  out=$(_flow_tasks add --ticket "$ID" --title "$title" --size "$size" "$@") || return 1
  printf '%s\n' "${out%%	*}"
  task_plan >/dev/null
}
task_list()  { _flow_tasks list; }
task_ready() { _flow_tasks ready; }   # tasks whose needs are done and waits decided; exit 1 = none
task_path()  { _flow_tasks path "$1"; }
task_set()   { _flow_tasks set "$1" "$2" --why "${3:-}" && task_plan >/dev/null; }  # $1 = T-id, $2 = todo|doing|blocked|done
task_plan()  { _flow_tasks plan; }   # mirrors tasks into ## Plan of spec.md
task_lint()  { _flow_tasks lint; }
task_model() { # $1 = T-id, $2 = format (env default): developer model from the task's model:/effort:, else pins, else its size
  local file size tier effort
  file=$(task_path "$1") || return 1
  size=$(sed -n 's/^size: *//p' "$file" | head -1)
  tier=$(sed -n 's/^model: *//p' "$file" | head -1)
  effort=$(sed -n 's/^effort: *//p' "$file" | head -1)
  resolve_model developer auto "${LEVEL:-}" "${2:-env}" "$size" "$tier" "$effort"
}

# --- test telemetry: which tests stop agents from breaking things -------------

telemetry_dir() {
  local d
  d=$(cfg_get "paths.telemetry" "")
  [ -n "$d" ] || d="$SPEC_DIR/telemetry"
  case "$d" in
    /*) ;;
    *) d="$REPO/$d" ;;
  esac
  printf '%s\n' "$d"
}

_flow_tests() { python3 "$SKILL_DIR/scripts/test_catches.py" --dir "$(telemetry_dir)" "$@"; }

run_tests() { # $1 = single|verify (default verify), $2 = filter appended to commands.singleTest; returns the test command's exit code
  local kind="${1:-verify}" filter="${2:-}" key cmd tree report tmp_report="" rc=0
  case "$kind" in
    single) key=singleTest ;;
    verify) key=verify ;;
    *) echo "run_tests: use single or verify" >&2; return 2 ;;
  esac
  cmd=$(cfg_get "commands.$key" "")
  [ -n "$cmd" ] || { echo "run_tests: commands.$key is not set in $CONFIG" >&2; return 2; }
  [ "$kind" = single ] && cmd="$cmd$filter"
  tree=$(snap) || return 2
  case "$cmd" in
    *'{junit}'*)
      tmp_report=$(mktemp "${TMPDIR:-/tmp}/spec-flow-junit.XXXXXX")
      report="$tmp_report"
      cmd=$(printf '%s' "$cmd" | sed "s|{junit}|$report|g")
      ;;
    *)
      report=$(cfg_get "commands.junitReport" "")
      [ -z "$report" ] || case "$report" in /*) ;; *) report="$REPO/$report" ;; esac
      [ -z "$report" ] || rm -f "$report"
      ;;
  esac
  (cd "$REPO" && eval "$cmd") || rc=$?
  _specflow record-run --kind "$kind" --tree "$tree" --rc "$rc" --ticket "${ID:-}" 2>/dev/null \
    || echo "telemetry: specflow binary missing; the run is not recorded for the gate" >&2
  if [ -n "$report" ] && [ -s "$report" ]; then
    _flow_tests observe "$report" --tree "$tree" --repo "$REPO" --tdir "${TDIR:-}" --ticket "${ID:-}" || true
  else
    echo "telemetry: no JUnit report (put {junit} in commands.$key or set commands.junitReport); nothing recorded" >&2
  fi
  [ -z "$tmp_report" ] || rm -f "$tmp_report"
  return "$rc"
}

test_catch() { local step="$1"; shift; _flow_tests catch "$@" --ticket "${ID:-}" --step "$step"; }  # manual: $1 = step, rest = test ids
test_flaky() { _flow_tests flaky "$@" --ticket "${ID:-}"; }
test_rank() { _flow_tests rank "$@"; }

# --- engine: the specflow binary guards every move ----------------------------

specflow_bin() {
  local bin="${SPECFLOW_BIN:-}"
  [ -n "$bin" ] && [ -x "$bin" ] || bin="$SKILL_DIR/bin/specflow"
  [ -x "$bin" ] || bin=$(command -v specflow 2>/dev/null || true)
  [ -n "$bin" ] && [ -x "$bin" ] || { echo "specflow binary not found (install spec-flow, or set SPECFLOW_BIN)" >&2; return 127; }
  printf '%s\n' "$bin"
}

_specflow() {
  local bin
  bin=$(specflow_bin) || return 127
  if [ -n "${SPEC:-}" ] && [ -f "$SPEC" ]; then
    SPEC_FLOW_SCRIPT="$SKILL_DIR/scripts/flow.sh" SPEC_FLOW_DIR="$SPEC_DIR" "$bin" --repo "$REPO" --spec "$SPEC" "$@"
  else
    SPEC_FLOW_SCRIPT="$SKILL_DIR/scripts/flow.sh" SPEC_FLOW_DIR="$SPEC_DIR" "$bin" --repo "$REPO" "$@"
  fi
}

advance() { _specflow advance "$@"; }        # $1 = state [--dry-run] [--note T] [--reason T]; exit 1 = refused, nothing moved
spec_status() { _specflow status "$@"; }     # state, approvals, what each next move still needs
spec_prompt() { _specflow prompt "$@"; }     # just-in-time brief for the current state
spec_block() { _specflow block "$@"; }       # $@ = reason: park at the current state
spec_adopt() { _specflow adopt "$@"; }       # --reason T: accept a state changed outside the engine
approve() { _specflow approve "$@"; }        # $1 = gate, rest = the owner's words (never approve for the owner)
prove() { _specflow prove "$@"; }            # $1 = AC<n>, rest = test ids; no args = every criterion and its proof

# --- ticket lifecycle & resolution -------------------------------------------

next_ticket_id() {
  local prefix max_n n dir base
  prefix=$(cfg_get "idPrefix" "PRJ")
  max_n=0
  if [ -d "$TICKETS_DIR" ]; then
    while IFS= read -r dir; do
      [ -n "$dir" ] || continue
      base=$(basename "$dir")
      n=$(printf '%s' "$base" | sed -E "s/^${prefix}-([0-9]+).*/\1/")
      case "$n" in
        ''|*[!0-9]*) ;;
        *) [ "$n" -gt "$max_n" ] && max_n="$n" ;;
      esac
    done <<EOF_DIRS
$(find "$TICKETS_DIR" -maxdepth 1 -type d -name "${prefix}-[0-9]*" 2>/dev/null)
EOF_DIRS
  fi
  if [ -d "$ADR_DIR" ]; then
    while IFS= read -r dir; do
      [ -n "$dir" ] || continue
      base=$(basename "$dir")
      n=$(printf '%s' "$base" | sed -E "s/^${prefix}-([0-9]+).*/\1/")
      case "$n" in
        ''|*[!0-9]*) ;;
        *) [ "$n" -gt "$max_n" ] && max_n="$n" ;;
      esac
    done <<EOF_ADRS
$(find "$ADR_DIR" -maxdepth 1 -name "${prefix}-[0-9]*" 2>/dev/null)
EOF_ADRS
  fi
  printf '%s-%s\n' "$prefix" "$((max_n + 1))"
}

open_ticket() { # $1 = title, $2 = optional ID, $3 = optional level, $4 = optional rigor, $5 = optional buildMode, $6 = optional mode
  init_repo
  local title="$1" req_id="${2:-}" lvl="${3:-}" rig="${4:-}" bmode="${5:-}" emode="${6:-}"
  local slug
  [ -n "$title" ] || { echo "open_ticket requires a title" >&2; return 1; }
  ID="${req_id:-$(next_ticket_id)}"
  TITLE="$title"
  slug=$(printf '%s' "$TITLE" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/^-//;s/-$//')
  [ -n "$slug" ] || slug="task"
  NAME="$ID-$slug"
  TDIR="$TICKETS_DIR/$NAME"
  SPEC="$TDIR/spec.md"

  if [ -d "$TDIR" ] || [ -n "$(find "$TICKETS_DIR" -maxdepth 1 -type d -name "$ID-*" 2>/dev/null)" ]; then
    echo "Ticket $ID already exists" >&2
    return 1
  fi

  LEVEL="${lvl:-$(cfg_get "defaults.level" "medium")}"
  RIGOR="${rig:-$(cfg_get "defaults.rigor" "pragmatic")}"
  BUILD_MODE="${bmode:-$(cfg_get "defaults.buildMode" "step-by-step")}"
  MODE="${emode:-$(cfg_get "defaults.executionMode" "session")}"

  mkdir -p "$TDIR/notes"
  cat > "$SPEC" <<EOF
---
id: $ID
title: $TITLE
step: analyst
status: todo
mode: $MODE
level: $LEVEL
rigor: $RIGOR
buildMode: $BUILD_MODE
branch: $BRANCH
repo: $REPO_NAME
flowVersion: $(spec_version)
created: $TODAY
updated: $TODAY
---
<!-- spec-card -->

# $ID — $TITLE

## Goal Anchor
- **Cel:** $TITLE
- **Gotowe:** (do doprecyzowania)
- **Poza zakresem:** (do doprecyzowania)

## Rules

## Summary

## Code Shape

## Plan

## Log
- $NOW — spec opened on \`$BRANCH\`
EOF

  cat > "$TDIR/summary.md" <<EOF
# $ID — $TITLE

## Where it stands

analyst · todo — spec opened ($NOW)

## Why

## What

## How

## Decisions
EOF

  board_sync >/dev/null
  echo "$ID ($TDIR)"
}

resolve_spec() { # $1 = ID (optional; defaults to single open spec on current branch)
  spec_check || return 1
  local target_id="${1:-}" matches="" count=0 f
  SPEC=""
  if [ -n "$target_id" ]; then
    SPEC=$(find "$TICKETS_DIR" -maxdepth 2 -type f -path "$TICKETS_DIR/${target_id}-*/spec.md" 2>/dev/null | head -1)
  else
    while IFS= read -r f; do
      [ -f "$f" ] || continue
      if grep -qx "branch: $BRANCH" "$f" && ! grep -qx "status: done" "$f"; then
        matches="${matches}${f}"$'\n'
        count=$((count + 1))
      fi
    done <<EOF_SPECS
$(find "$TICKETS_DIR" -maxdepth 2 -type f -name "spec.md" 2>/dev/null | sort)
EOF_SPECS
    if [ "$count" -eq 1 ]; then
      SPEC=$(printf '%s' "$matches" | sed -n '1p')
    elif [ "$count" -gt 1 ]; then
      echo "Multiple open specs on branch '$BRANCH'; pass explicit ID:" >&2
      printf '%s' "$matches" >&2
      return 1
    fi
  fi

  [ -n "$SPEC" ] && [ -f "$SPEC" ] || { echo "No matching spec for '${target_id:-$BRANCH}'" >&2; return 1; }
  TDIR=$(dirname "$SPEC")
  NAME=$(basename "$TDIR")
  ID=$(sed -n 's/^id: *//p' "$SPEC" | head -1)
  TITLE=$(sed -n 's/^title: *//p' "$SPEC" | head -1)
  MODE=$(sed -n 's/^mode: *//p' "$SPEC" | head -1); MODE=${MODE:-$(cfg_get "defaults.executionMode" "session")}
  LEVEL=$(sed -n 's/^level: *//p' "$SPEC" | head -1); LEVEL=${LEVEL:-medium}
  RIGOR=$(sed -n 's/^rigor: *//p' "$SPEC" | head -1); RIGOR=${RIGOR:-$(cfg_get "defaults.rigor" "pragmatic")}
  BUILD_MODE=$(sed -n 's/^buildMode: *//p' "$SPEC" | head -1); BUILD_MODE=${BUILD_MODE:-$(cfg_get "defaults.buildMode" "step-by-step")}
}

finished() { # $1 = actor
  local p
  p=$(note "$1" 2>/dev/null) || return 1
  [ -f "$p" ] || return 1
  sed -nE 's/^- [0-9-]+ [0-9:]+ — (work started|work written|feedback written).*/\1/p' "$p" \
    | tail -1 | grep -qx 'feedback written'
}

reopen() { # $1 = actor, $2 = why
  finished "$1" || return 0
  note_log "$(note "$1")" "work started: $2"
}

after() {
  case "$1" in
    analyst)    echo researcher ;;
    researcher) echo architect ;;
    architect)  echo developer ;;
    developer)  echo qa ;;
    qa)         echo close ;;
  esac
}

next_actor() {
  local cur_step cur_st
  cur_step=$(sed -n 's/^step: *//p' "$SPEC" | head -1)
  cur_st=$(sed -n 's/^status: *//p' "$SPEC" | head -1)
  if   [ "$cur_st" = "done" ];    then NEXT="closed"
  elif [ "$cur_st" = "blocked" ]; then NEXT="$cur_step"
  elif [ "$cur_st" = "todo" ];    then NEXT="analyst"
  elif [ "$cur_step" = "done" ];  then NEXT="close"
  elif finished "$cur_step";      then NEXT=$(after "$cur_step")
  else NEXT="$cur_step"
  fi
  echo "$ID: $cur_step/$cur_st -> $NEXT"
  grep '^- [0-9]' "$SPEC" | tail -1 || true
}

# --- snapshots & HTML brief ---------------------------------------------------

snap() {
  local idx_copy tree_sha
  idx_copy=$(mktemp)
  cp "$(git -C "$REPO" rev-parse --path-format=absolute --git-path index)" "$idx_copy" 2>/dev/null || rm -f "$idx_copy"
  GIT_INDEX_FILE="$idx_copy" git -C "$REPO" add -A >/dev/null 2>&1 \
    || { rm -f "$idx_copy"; echo "snap: git add -A failed in $REPO" >&2; return 1; }
  tree_sha=$(GIT_INDEX_FILE="$idx_copy" git -C "$REPO" write-tree 2>/dev/null)
  rm -f "$idx_copy"
  [ -n "$tree_sha" ] || { echo "snap: failed to write tree" >&2; return 1; }
  printf '%s\n' "$tree_sha"
}

render_brief() { # $1 = optional brief.json path (defaults to $TDIR/brief.json); lint warnings go to stderr
  local in_json="${1:-$TDIR/brief.json}" out_html
  [ -f "$in_json" ] || { echo "render_brief: missing $in_json" >&2; return 1; }
  out_html="$(dirname "$in_json")/brief.html"
  python3 "$SKILL_DIR/scripts/render_brief.py" --template-dir "$SPEC_DIR/brief" \
    "$in_json" "$out_html" >/dev/null || return 1
  echo "$out_html"
}

# Serve $TDIR/brief.html on 127.0.0.1 and block until the owner clicks "Wyślij do agenta".
# Prints the answers (Markdown) and ANSWERS_FILE=... on stdout, the URL as BRIEF_URL=... on stderr.
# Run it so that its exit wakes the agent (Claude Code: run_in_background). Options pass through:
#   --push auto|rex|tmux   also type a pointer into the agent's terminal pane (agents without wake-up)
#   --timeout S            give up after S seconds (default 4h, exit 2), --agent NAME label, --port N
brief_wait() {
  local open_flag="" push
  [ -n "${TDIR:-}" ] || { echo "brief_wait: run resolve_spec first" >&2; return 1; }
  [ -f "$TDIR/brief.html" ] || render_brief >/dev/null || return 1
  if [ "$(cfg_get "defaults.autoOpenBrief" "true")" = "true" ] && [ "${SPEC_NO_OPEN:-0}" != "1" ]; then
    open_flag="--open"
  fi
  push=$(cfg_get "defaults.briefPush" "none")
  python3 "$SKILL_DIR/scripts/brief_server.py" --dir "$TDIR" --id "$ID" --push "$push" \
    ${open_flag:+"$open_flag"} "$@"
}

brief_answers() { # [--consume] prints pending owner answers from brief.html, fails when there are none;
  # --consume (after recording them) archives answers.md as answers.applied.md
  [ -f "$TDIR/answers.md" ] || return 1
  if [ -f "$TDIR/brief.html" ] && [ "$TDIR/brief.html" -nt "$TDIR/answers.md" ]; then
    return 1 # answers belong to an older brief
  fi
  if [ "${1:-}" = "--consume" ]; then
    mv -f "$TDIR/answers.md" "$TDIR/answers.applied.md"
    return 0
  fi
  cat "$TDIR/answers.md"
}

# --- local board --------------------------------------------------------------

col_of() {
  case "$1" in
    analyst)    echo "Analyst" ;;
    researcher) echo "Researcher" ;;
    architect)  echo "Architect" ;;
    developer)  echo "Developer" ;;
    qa)         echo "QA" ;;
    done)       echo "Done" ;;
    *)          echo "Backlog" ;;
  esac
}

board_init() {
  mkdir -p "$SPEC_DIR" "$TICKETS_DIR"
  if [ -f "$BOARD" ] && grep -q '^- \[' "$BOARD"; then
    echo "board already has cards; left untouched"
    return 0
  fi
  cat > "$BOARD" <<'EOF'
# Spec Flow Board

## Backlog

## Analyst

## Researcher

## Architect

## Developer

## QA

## Done
EOF
  echo "board scaffolded at $BOARD"
}

board_sync() {
  [ -f "$BOARD" ] || board_init >/dev/null
  python3 - "$TICKETS_DIR" "$BOARD" <<'PY'
import re, sys
from pathlib import Path

tickets_dir = Path(sys.argv[1])
board_path = Path(sys.argv[2])

cols = ["Backlog", "Analyst", "Researcher", "Architect", "Developer", "QA", "Done"]
buckets = {c: [] for c in cols}
col_map = {
    "analyst": "Analyst",
    "researcher": "Researcher",
    "architect": "Architect",
    "developer": "Developer",
    "qa": "QA",
    "done": "Done",
}

if tickets_dir.is_dir():
    for spec_file in sorted(tickets_dir.glob("*/spec.md")):
        text = spec_file.read_text(encoding="utf-8", errors="replace")
        if "<!-- spec-card -->" not in text:
            continue
        def field(name, default=""):
            m = re.search(rf"^{name}:\s*(.+)$", text, re.MULTILINE)
            return m.group(1).strip() if m else default

        sid = field("id")
        title = field("title")
        step = field("step", "analyst")
        st = field("status", "todo")
        lvl = field("level", "medium")
        rig = field("rigor", "pragmatic")
        bmode = field("buildMode", "step-by-step")

        if st == "done":
            col = "Done"
            box = "x"
        elif st == "todo":
            col = "Backlog"
            box = " "
        else:
            col = col_map.get(step, "Backlog")
            box = " "

        rel = spec_file.parent.name
        buckets[col].append(
            f"- [{box}] `{sid}` {title} ({lvl}/{rig}/{bmode}, {st}) — `tickets/{rel}/spec.md`"
        )

lines = ["# Spec Flow Board", ""]
for col in cols:
    lines.append(f"## {col}")
    if buckets[col]:
        lines.extend(buckets[col])
    lines.append("")

board_path.write_text("\n".join(lines), encoding="utf-8")
summary = " · ".join(f"{c} {len(buckets[c])}" for c in cols if buckets[c])
print(summary or "board empty")
PY
}

board_show() {
  [ -f "$BOARD" ] || { echo "No board at $BOARD. Run init_repo or /spec-board init."; return 1; }
  cat "$BOARD"
}
