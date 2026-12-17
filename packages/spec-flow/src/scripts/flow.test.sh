#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
FLOW="$SCRIPT_DIR/flow.sh"

TMP=$(mktemp -d)
ENGINE_TMP=$(mktemp -d)
trap 'rm -rf "$TMP" "$ENGINE_TMP"' EXIT

# The engine binary: $SPECFLOW_BIN, the skill's bin/, PATH, or built from ../../engine for a source checkout.
if [ -z "${SPECFLOW_BIN:-}" ] && [ ! -x "$SCRIPT_DIR/../bin/specflow" ] && ! command -v specflow >/dev/null 2>&1; then
  if [ -d "$SCRIPT_DIR/../../engine" ] && command -v go >/dev/null 2>&1; then
    (cd "$SCRIPT_DIR/../../engine" && go build -o "$ENGINE_TMP/specflow" .)
    export SPECFLOW_BIN="$ENGINE_TMP/specflow"
  else
    echo "flow.test.sh: no specflow binary (set SPECFLOW_BIN)" >&2
    exit 1
  fi
fi

git -C "$TMP" init -q
git -C "$TMP" config user.email "test@example.com"
git -C "$TMP" config user.name "Test User"
echo "initial" > "$TMP/README.md"
git -C "$TMP" add README.md
git -C "$TMP" commit -qm "init"

(
  cd "$TMP"
  export SPEC_NO_OPEN=1
  . "$FLOW"

  # 1. init_repo and git exclusion
  init_repo
  [ -f "$TMP/.spec-flow/config.json" ]
  [ -f "$TMP/.spec-flow/board.md" ]
  grep -qxF '.spec-flow/' "$TMP/.git/info/exclude"
  [ -z "$(git -C "$TMP" status --porcelain)" ]

  # 2. cfg_get defaults
  [ "$(cfg_get defaults.rigor)" = "pragmatic" ]
  [ "$(cfg_get defaults.buildMode)" = "step-by-step" ]
  [ "$(cfg_get defaults.autoCommit)" = "false" ]

  # 3. resolve_model across providers and roles
  eval "$(resolve_model researcher antigravity medium env)"
  [ "$MODEL_TIER" = "fast" ]
  [ "$MODEL_NAME" = "flash" ]

  eval "$(resolve_model developer claude-code medium env)"
  [ "$MODEL_TIER" = "balanced" ]
  [ "$MODEL_NAME" = "sonnet" ]
  [ "$MODEL_EFFORT" = "high" ]

  eval "$(resolve_model reviewer claude-code light env)"
  [ "$MODEL_TIER" = "balanced" ]

  # 4. open_ticket, resolve_spec, notes, sections, bump, next_actor
  open_ticket "Add webhook retry queue" >/dev/null
  resolve_spec
  [ -n "$ID" ]
  [ "$LEVEL" = "medium" ]
  [ "$RIGOR" = "pragmatic" ]
  [ "$BUILD_MODE" = "step-by-step" ]

  open_note analyst balanced "Analyst — why"
  BODY=$(mktemp)
  printf 'Problem & Done criteria.\n' > "$BODY"
  set_section "$(note analyst)" Work "$BODY"
  rm -f "$BODY"
  note_log "$(note analyst)" "work written"
  note_log "$(note analyst)" "feedback written"

  bump researcher doing "analyst done"
  [ "$(next_actor | head -1 | awk '{print $NF}')" = "researcher" ]

  # 5. set_level owner floor protection
  set_level medium "owner: initial floor"
  if set_level light "architect: try lower" 2>/dev/null; then
    echo "Expected non-owner lowering below owner floor to fail" >&2
    exit 1
  fi
  set_level high "architect: tripwire fired"
  [ "$LEVEL" = "high" ]

  # 6. reopen and rigor/buildMode switching
  set_rigor standard
  [ "$RIGOR" = "standard" ]
  set_build_mode autopilot
  [ "$BUILD_MODE" = "autopilot" ]
  reopen analyst "user reopened"
  ! finished analyst

  # 7. render_brief produces valid HTML with escaped content
  cat > "$TDIR/brief.json" <<'JSON'
{
  "id": "TMP-1",
  "title": "Test <script> & Brief",
  "level": "medium",
  "rigor": "pragmatic",
  "buildMode": "step-by-step",
  "northStar": {
    "purpose": "Retry failed webhooks safely",
    "done": ["Failed webhook retried up to 3 times"],
    "outOfScope": ["Admin dashboard UI"]
  },
  "flow": {
    "before": [{"label": "Direct HTTP call", "detail": "Drops on timeout"}],
    "after": [{"label": "Queue job", "detail": "Retries with backoff"}]
  },
  "codeShape": [
    {"step": 1, "action": "create", "symbol": "DispatchWebhookJob", "path": "app/Jobs/DispatchWebhookJob.php", "responsibility": "Only dispatches single webhook delivery"}
  ],
  "decisions": [
    {
      "id": "D1",
      "title": "Gdzie trzymamy stan retry?",
      "problem": "Brak licznika prób.",
      "example": "Klient X ma timeout o 12:00.",
      "options": [
        {"key": "A", "label": "Wbudowany retry Laravel Queue", "recommended": true, "benefit": "Zero migracji", "cost": "Brak historii w UI"},
        {"key": "B", "label": "Osobna tabela webhook_attempts", "recommended": false, "benefit": "Pełna historia", "cost": "Migracja i model"}
      ]
    }
  ],
  "assumptions": [
    {"id": "A1", "assumption": "Max 3 próby co 60s", "reason": "Domyślne dla pragmatycznego rygoru"}
  ]
}
JSON
  OUT_HTML=$(render_brief)
  [ -f "$OUT_HTML" ]
  grep -q 'Test &lt;script&gt; &amp; Brief' "$OUT_HTML"
  grep -q 'Kopiuj odpowiedzi dla agenta' "$OUT_HTML"
  grep -q 'Wyślij do agenta' "$OUT_HTML"
  ! grep -q '{{[A-Z_]*}}' "$OUT_HTML" || exit 1

  # 7a. mermaid diagrams are embedded as escaped source; overlong text is linted on stderr
  mkdir -p "$TMP/lint"
  python3 - "$TDIR/brief.json" "$TMP/lint/brief.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
data["flow"]["diagram"] = "flowchart LR\n  A[\"<b>Client</b>\"] --> B[Queue]"
data["diagrams"] = [{"title": "States", "mermaid": "stateDiagram-v2\n  [*] --> done"}]
data["decisions"][0]["problem"] = "x" * 300
json.dump(data, open(sys.argv[2], "w"))
PY
  LINT_HTML=$(render_brief "$TMP/lint/brief.json" 2>"$TMP/lint/stderr")
  [ "$(grep -c 'class="diagram"' "$LINT_HTML")" -eq 2 ]
  grep -q '&lt;b&gt;Client&lt;/b&gt;' "$LINT_HTML"
  grep -q 'decisions\[0\].problem: 300' "$TMP/lint/stderr"
  ! python3 "$SKILL_DIR/scripts/render_brief.py" --strict "$TMP/lint/brief.json" "$TMP/lint/strict.html" 2>/dev/null || exit 1
  # repo override of the template wins over the skill's
  mkdir -p "$SPEC_DIR/brief"
  printf '.override-marker{}\n' > "$SPEC_DIR/brief/brief.css"
  grep -q 'override-marker' "$(render_brief)"
  rm -rf "$SPEC_DIR/brief"
  OUT_HTML=$(render_brief)

  # 7b. brief_wait serves the brief and returns the owner's answers
  ! brief_answers >/dev/null || exit 1
  brief_wait --url-file "$TMP/brief.url" --timeout 60 >"$TMP/wait.out" 2>"$TMP/wait.err" &
  WAIT_PID=$!
  for _ in $(seq 1 50); do [ -s "$TMP/brief.url" ] && break; sleep 0.1; done
  python3 - "$(cat "$TMP/brief.url")" <<'PY'
import json, sys, urllib.request, urllib.error
url = sys.argv[1]
base, token = url.split("/brief.html?token=")
assert b"Wy\xc5\x9blij do agenta" in urllib.request.urlopen(url).read()
try:
    urllib.request.urlopen(base + "/answers?token=wrong", data=b"{}")
    raise SystemExit("wrong token accepted")
except urllib.error.HTTPError as err:
    assert err.code == 403, err.code
body = json.dumps({"markdown": "### Odpowiedzi\n- D1: B", "answers": {"decisions": [{"id": "D1", "pick": "B"}]}}).encode()
req = urllib.request.Request(base + "/answers?token=" + token, data=body, headers={"Content-Type": "application/json"})
assert json.load(urllib.request.urlopen(req))["ok"] is True
PY
  wait "$WAIT_PID"
  grep -q -- '- D1: B' "$TMP/wait.out"
  grep -q "ANSWERS_FILE=$TDIR/answers.md" "$TMP/wait.out"
  [ "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["answers"]["decisions"][0]["pick"])' "$TDIR/answers.json")" = "B" ]
  [ ! -f "$TDIR/brief.server.json" ]
  brief_answers | grep -q -- '- D1: B'
  brief_answers --consume
  ! brief_answers >/dev/null || exit 1
  [ -f "$TDIR/answers.applied.md" ]

  # 8. snap diff check
  T1=$(snap)
  echo "change" > "$TMP/newfile.txt"
  T2=$(snap)
  git -C "$TMP" diff --name-only "$T1" "$T2" | grep -qx 'newfile.txt'

  # 9. board_sync and board_show
  board_sync >/dev/null
  board_show | grep -q "$ID"

  # 10. rules: legacy config rules migrate into one file per rule
  grep -qx '## Rules' "$SPEC"
  python3 - "$CONFIG" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1]))
cfg["brownfield"] = {"enabled": True, "rules": ["Keep web handlers thin: route -> action -> template."]}
json.dump(cfg, open(sys.argv[1], "w"), indent=2)
PY
  rules_list 2>/dev/null | grep -q '`legacy-1` (blocks · \*) Keep web handlers thin'
  rules_migrate >/dev/null 2>&1
  [ "$(cfg_get brownfield.rules none)" = "none" ]
  [ "$(cfg_get brownfield.enabled)" = "true" ]
  [ -f "$(rules_dir)/keep-web-handlers-thin-route.md" ]
  rules_list 2>/dev/null | grep -q '`keep-web-handlers-thin-route` (blocks · \*)'
  if rules_list 2>/dev/null | grep -q legacy; then
    echo "Expected no legacy rules after migrate" >&2
    exit 1
  fi
  [ -z "$(git -C "$TMP" status --porcelain --ignored=no -- .spec-flow)" ]

  # 11. rules: scoped rules load only for matching paths
  RULE=$(mktemp)
  cat > "$RULE" <<'EOF'
iOS screens are MVVM: view, view model, view-model tests; no logic in views.

## Why
Views stay dumb so view models are testable without UI.
EOF
  rules_add ios-mvvm 'ios/**' blocks "$ID" < "$RULE" >/dev/null
  if rules_add ios-mvvm 'ios/**' blocks "$ID" < "$RULE" 2>/dev/null; then
    echo "Expected duplicate rule id to fail" >&2
    exit 1
  fi
  rm -f "$RULE"
  grep -qx "source: $ID" "$(rules_dir)/ios-mvvm.md"
  rules_for ios/App/HomeScreen.swift | grep -q '`ios-mvvm`'
  rules_for ios | grep -q '`ios-mvvm`'
  rules_for src/web/app.py | grep -q '`keep-web-handlers-thin-route`'
  if rules_for src/web/app.py | grep -q '`ios-mvvm`'; then
    echo "Expected ios rule to stay out of a web-only ticket" >&2
    exit 1
  fi

  # 12. rules: no paths means the files changed on this branch
  mkdir -p "$TMP/ios/App"
  echo "struct HomeScreen {}" > "$TMP/ios/App/HomeScreen.swift"
  rules_for | grep -q '`ios-mvvm`'

  # 13. pin_rules writes the digest into spec.md, also on specs without ## Rules
  pin_rules ios/App/HomeScreen.swift >/dev/null
  sed -n '/^## Rules$/,/^## Summary$/p' "$SPEC" | grep -q '`ios-mvvm`'
  awk '$0 != "## Rules"' "$SPEC" > "$SPEC.tmp" && mv "$SPEC.tmp" "$SPEC"
  pin_rules src/web/app.py >/dev/null
  [ "$(grep -c '^## Rules$' "$SPEC")" -eq 1 ]
  sed -n '/^## Rules$/,/^## Summary$/p' "$SPEC" | grep -q '`keep-web-handlers-thin-route`'

  # 14. rules_lint: untracked files count, a scope with no files is stale, a broken rule fails
  if rules_lint | grep -q "scope 'ios/\*\*'"; then
    echo "Expected untracked ios/ files to keep the ios rule alive" >&2
    exit 1
  fi
  rm -rf "$TMP/ios"
  rules_lint | grep -q "scope 'ios/\*\*' matches no file in the repo"
  printf -- '---\nid: broken\nseverity: maybe\n---\n\nBroken rule.\n' > "$(rules_dir)/broken.md"
  if rules_lint >/dev/null; then
    echo "Expected rules_lint to fail on invalid severity" >&2
    exit 1
  fi
  rm -f "$(rules_dir)/broken.md"
  rules_lint >/dev/null

  # 15. rules_check: a shell check fails on its scope, prints where and how to fix; `should` never blocks
  mkdir -p "$TMP/src/web"
  cat > "$TMP/src/web/app.py" <<'EOF'
@app.get("/items")
def items(db):
    rows = db.execute("select * from items")
    return f"<ul>{rows}</ul>"
EOF
  printf -- '---\nid: no-inline-html\nscope: src/web/**\nseverity: blocks\ncheck: ! grep -HnE %s {files}\nfix: Render HTML with a template.\n---\n\nNo HTML in Python strings.\n' "'f\"<'" > "$(rules_dir)/no-inline-html.md"
  rules_list 2>/dev/null | grep -q '`no-inline-html` (blocks · src/web/\*\* · checked)'
  if CHECK_OUT=$(rules_check src/web/app.py); then
    echo "Expected rules_check to fail on a blocking rule" >&2
    exit 1
  fi
  printf '%s\n' "$CHECK_OUT" | grep -q '^✗ no-inline-html (blocks)'
  printf '%s\n' "$CHECK_OUT" | grep -q 'src/web/app.py:4:'
  printf '%s\n' "$CHECK_OUT" | grep -q 'fix: Render HTML with a template.'
  rules_check README.md | grep -q '1 not in scope'
  sed -i.bak 's/^severity: blocks$/severity: should/' "$(rules_dir)/no-inline-html.md" && rm -f "$(rules_dir)/no-inline-html.md.bak"
  rules_check src/web/app.py | grep -q '1 failed (0 blocking)'

  # 16. rules_check with ast-grep: <id>.yml next to the rule; rules_lint wants the .yml
  if command -v ast-grep >/dev/null 2>&1 || [ -n "${SPEC_FLOW_AST_GREP:-}" ]; then
    printf -- '---\nid: thin-handlers\nscope: src/web/**\nseverity: blocks\ncheck: ast-grep\n---\n\nHandlers do not query the database.\n' > "$(rules_dir)/thin-handlers.md"
    if rules_lint >/dev/null; then
      echo "Expected rules_lint to fail on an ast-grep check without its .yml" >&2
      exit 1
    fi
    cat > "$(rules_dir)/thin-handlers.yml" <<'EOF'
id: thin-handlers
language: python
rule:
  pattern: $DB.execute($$$)
  inside:
    kind: decorated_definition
    stopBy: end
message: Handler queries the database
note: Move the query into a service and call it from the handler.
EOF
    rules_lint >/dev/null
    if CHECK_OUT=$(rules_check src/web/app.py); then
      echo "Expected the ast-grep check to fail" >&2
      exit 1
    fi
    printf '%s\n' "$CHECK_OUT" | grep -q 'src/web/app.py:3: rows = db.execute'
    printf '%s\n' "$CHECK_OUT" | grep -q 'note: Move the query into a service'
    sed -i.bak 's/db.execute(.*)/items_service.all()/' "$TMP/src/web/app.py" && rm -f "$TMP/src/web/app.py.bak"
    rules_check src/web/app.py | grep -q '^✓ thin-handlers'

    # 17. feature map: sync writes entry points, keeps Features, check flags stale paths
    feature_map_sync >/dev/null
    MAP=$(feature_map_path)
    grep -q '| GET /items | items | src/web/app.py:1 |' "$MAP"
    feature_map_check | grep -q '1 unmapped entry-point files'
    python3 - "$MAP" <<'PY2'
import sys
path = sys.argv[1]
text = open(path).read().replace("## Entry points", "### Items\n- entry: src/web/app.py:items -> src/web/gone.py\n\n## Entry points", 1)
open(path, "w").write(text)
PY2
    feature_map_sync >/dev/null
    grep -q '^### Items$' "$MAP"
    feature_map_check | grep -q 'warning: src/web/gone.py does not exist'
    feature_map_check | grep -q '0 unmapped entry-point files'
  elif [ -n "${SPEC_FLOW_REQUIRE_AST_GREP:-}" ]; then
    echo "ast-grep is required but missing" >&2
    exit 1
  else
    echo "flow.test.sh: ast-grep not found, skipped checks 16-17" >&2
  fi

  # 18. decision ledger: find before asking, open questions escalate, cites rank, refutes surface
  if decision_find "retry state" >/dev/null; then
    echo "Expected an empty ledger to have no answer" >&2
    exit 1
  fi
  D1=$(decision_add "Where does webhook retry state live?" "Laravel queue retries" "No migration" owner 'app/Jobs/**')
  [ "$D1" = "D-1" ]
  decision_find webhook retry | grep -q '`D-1` Where does webhook retry state live? → Laravel queue retries (owner)'
  decision_find --path app/Jobs/DispatchWebhookJob.php | grep -q '`D-1`'
  if decision_find --path ios/App.swift >/dev/null; then
    echo "Expected an out-of-scope path to find nothing" >&2
    exit 1
  fi
  D2=$(decision_ask "Do retries notify the customer?" "Yes, by email" "No")
  [ "$D2" = "D-2" ]
  [ "$(decision_ask "Do retries notify the customer?" "Yes, by email" "No")" = "D-2" ]
  decision_review | grep -q '`D-2` OPEN Do retries notify the customer? \[Yes, by email | No\]'
  D3=$(decision_add "Backoff between retries" "60s fixed" "Simplest" agent)
  decision_cite "step 1" "$D1" "$D3"
  decision_cite "step 2" "$D3"
  decision_review | grep -q '`D-3` Backoff between retries → 60s fixed (agent · 2 cites)'
  if decision_review | grep -q '`D-1`'; then
    echo "Expected an owner decision to stay out of the review queue" >&2
    exit 1
  fi
  decision_refute "$D3" "tests/Feature/WebhookTest.php: 60s backoff floods the partner API"
  decision_review | sed -n '/Refuted by agents/,/^$/p' | grep -q '`D-3`'
  decision_answer "$D2" "No"
  decision_confirm "$D3"
  [ "$(decision_review)" = "nothing waits on the owner" ]
  D4=$(decision_add "Backoff between retries" "exponential, 3 tries" "" owner)
  decision_supersede "$D3" "$D4"
  if decision_cite "step 3" "$D3" 2>/dev/null; then
    echo "Expected citing a superseded decision to fail" >&2
    exit 1
  fi
  decision_list | grep -q '`D-4`'
  if decision_list | grep -q '`D-3`'; then
    echo "Expected superseded decisions hidden from list" >&2
    exit 1
  fi
  decision_show "$D1" | grep -q "cited by $ID step 1"
  [ -z "$(git -C "$TMP" status --porcelain --ignored=no -- .spec-flow)" ]

  # 19. test telemetry from snapshots: catch, rewritten test, new proof test, flaky, environment
  RUNNER="$(dirname "$TMP")/runner-$$.py"
  cat > "$RUNNER" <<'PYRUN'
import os, sys
from pathlib import Path
def case(name, ok, cls="tests.test_calc"):
    return f'<testcase classname="{cls}" name="{name}">' + ("" if ok else '<failure message="x"/>') + "</testcase>"
calc = Path("src/calc.txt").read_text().strip() if Path("src/calc.txt").exists() else ""
test_src = Path("tests/test_calc.py").read_text()
down = os.environ.get("ENVDOWN") == "1"
cases = [
    case("test_add", not down and (calc == "ok" or "accept bad" in test_src)),
    case("test_sig", not down and os.environ.get("FLIP") != "1"),
    case("test_other", not down),
]
if "def test_more" in test_src:
    cases.append(case("test_more", not down and Path("src/more.txt").exists()))
if Path("tests/test_new.py").exists():
    cases.append(case("test_new", not down and Path("src/feature.txt").exists(), "tests.test_new"))
Path(sys.argv[1]).write_text("<testsuites><testsuite name='s'>" + "".join(cases) + "</testsuite></testsuites>")
sys.exit(0 if all("failure" not in c for c in cases) else 1)
PYRUN
  python3 - "$CONFIG" "$RUNNER" <<'PYCFG'
import json, sys
cfg = json.load(open(sys.argv[1]))
cfg["commands"]["verify"] = "python3 " + sys.argv[2] + " {junit}"
json.dump(cfg, open(sys.argv[1], "w"), indent=2)
PYCFG
  mkdir -p "$TMP/src" "$TMP/tests"
  echo ok > "$TMP/src/calc.txt"
  echo "def test_add(): pass" > "$TMP/tests/test_calc.py"
  git -C "$TMP" add src/calc.txt tests/test_calc.py && git -C "$TMP" commit -qm "calc"
  run_tests verify | grep -q 'telemetry: 3 tests, 0 failing; no change'
  echo bad > "$TMP/src/calc.txt"
  if run_tests verify >/dev/null; then
    echo "Expected run_tests to return the failing test command's code" >&2
    exit 1
  fi
  echo ok > "$TMP/src/calc.txt"
  run_tests verify | grep -q '1 catch'
  echo bad > "$TMP/src/calc.txt"
  run_tests verify >/dev/null || true
  echo "# accept bad" >> "$TMP/tests/test_calc.py"
  run_tests verify | grep -q '1 rewritten'
  echo ok > "$TMP/src/calc.txt"
  echo "def test_new(): pass" > "$TMP/tests/test_new.py"
  run_tests verify >/dev/null || true
  echo feature > "$TMP/src/feature.txt"
  run_tests verify | grep -q 'telemetry: 4 tests, 0 failing; no change'
  echo "def test_more(): pass" >> "$TMP/tests/test_calc.py"
  run_tests verify >/dev/null || true
  echo more > "$TMP/src/more.txt"
  run_tests verify | grep -q 'telemetry: 5 tests, 0 failing; no change'
  OUT=$(FLIP=1 run_tests verify || true)
  printf '%s\n' "$OUT" | grep -q '1 flaky'
  run_tests verify | grep -q 'no change'
  OUT=$(ENVDOWN=1 run_tests verify || true)
  printf '%s\n' "$OUT" | grep -q 'treated as environment, nothing recorded'
  run_tests verify | grep -q 'no change'
  test_catch 2 "tests/test_calc.py::test_add" >/dev/null
  test_rank | head -1 | grep -qF '+2 `tests.test_calc::test_add` (2 catches in 1 tickets, 1 rewritten'
  test_rank | grep -qF -- '-2 `tests.test_calc::test_sig` (0 catches in 1 tickets, 1 flaky'
  if test_rank | grep -q test_new; then
    echo "Expected a new proof test going green to stay out of telemetry" >&2
    exit 1
  fi
  python3 - "$CONFIG" <<'PYCFG'
import json, sys
cfg = json.load(open(sys.argv[1]))
cfg["commands"]["verify"] = "true"
json.dump(cfg, open(sys.argv[1], "w"), indent=2)
PYCFG
  OUT=$(run_tests verify 2>&1)
  printf '%s\n' "$OUT" | grep -q 'no JUnit report'
  rm -f "$RUNNER"
  git -C "$TMP" rm -rq --cached src tests >/dev/null
  rm -rf "$TMP/src/calc.txt" "$TMP/src/feature.txt" "$TMP/src/more.txt" "$TMP/tests"
  git -C "$TMP" commit -qm "drop calc"

  # 20. tasks: one file per step under the ticket, rules and goal copied in, plan mirrored into spec.md
  [ "$(task_list)" = "no tasks" ]
  T1=$(task_add "Dispatch webhook job" S --decision "$D1" --proof tests/WebhookTest.php -- src/web/app.py tests/WebhookTest.php)
  [ "$T1" = "T1" ]
  TASK1=$(task_path T1)
  case "$TASK1" in "$TDIR/tasks/T1-dispatch-webhook-job.md") ;; *) echo "unexpected task path $TASK1" >&2; exit 1 ;; esac
  grep -qx 'files: \[src/web/app.py, tests/WebhookTest.php\]' "$TASK1"
  grep -q '^Ticket goal: Add webhook retry queue$' "$TASK1"
  sed -n '/^## Decisions$/,/^## Rules$/p' "$TASK1" | grep -q "\`$D1\` Where does webhook retry state live? → Laravel queue retries"
  sed -n '/^## Rules$/,/^## Done when$/p' "$TASK1" | grep -q '`no-inline-html`'
  if sed -n '/^## Rules$/,/^## Done when$/p' "$TASK1" | grep -q '`ios-mvvm`'; then
    echo "Expected only rules matching the task's files" >&2
    exit 1
  fi
  D5=$(decision_ask "Notify partner on final failure?" "Yes" "No")
  T2=$(task_add "Retry policy" L --needs T1 --decision "$D4" --waits "$D5" --proof tests/RetryPolicyTest.php -- src/retry.py tests/RetryPolicyTest.php)
  [ "$T2" = "T2" ]
  if task_add "Bad" M --needs T9 -- src/x.py 2>/dev/null; then
    echo "Expected an unknown dependency to fail" >&2
    exit 1
  fi
  if task_add "Bad" M --decision D-99 -- src/x.py 2>/dev/null; then
    echo "Expected a decision missing from the ledger to fail" >&2
    exit 1
  fi
  sed -n '/^## Plan$/,/^## Log$/p' "$SPEC" | grep -qF -- "- [ ] T1 — Dispatch webhook job (S · #$D1)"
  sed -n '/^## Plan$/,/^## Log$/p' "$SPEC" | grep -qF -- "- [ ] T2 — Retry policy (L · #$D4 · needs T1 · waits #$D5)"
  [ "$(task_ready | cut -f1)" = "T1" ]
  if task_set T2 doing 2>/dev/null; then
    echo "Expected a task with open needs to refuse to start" >&2
    exit 1
  fi
  task_set T1 done "proof green" >/dev/null
  grep -qF -- "- [x] T1 — Dispatch webhook job" "$SPEC"
  if task_ready >/dev/null 2>&1; then
    echo "Expected T2 to wait on the open decision" >&2
    exit 1
  fi
  WAITING=$(task_ready 2>&1 || true)
  printf '%s\n' "$WAITING" | grep -q "T2 waits on #$D5"
  decision_answer "$D5" "No" >/dev/null
  [ "$(task_ready | cut -f1)" = "T2" ]
  [ "$(grep -c '<!-- tasks -->' "$SPEC")" -eq 1 ]
  task_lint | grep -q '2 tasks; 0 errors'

  # 21. model routing: size is difficulty (S fast, M/L balanced, XL strong); level high floors; retry escalates
  eval "$(LEVEL=medium task_model T1)"
  [ "$MODEL_TIER" = "fast" ] && [ "$MODEL_SOURCE" = "size" ]
  eval "$(LEVEL=medium task_model T2)"
  [ "$MODEL_TIER" = "balanced" ]
  eval "$(resolve_model developer claude-code medium env XL)"
  [ "$MODEL_TIER" = "strong" ] && [ "$MODEL_NAME" = "opus" ]
  eval "$(resolve_model developer claude-code high env S)"
  [ "$MODEL_TIER" = "balanced" ]
  eval "$(resolve_model reviewer claude-code light env XL)"
  [ "$MODEL_TIER" = "strong" ]

  # 21b. pins: role pin beats size and level, task pin beats role pin, retry beats both; concrete model + effort
  python3 - "$CONFIG" <<'PYCFG'
import json, sys
c = json.load(open(sys.argv[1]))
c["modelsOverride"] = {"pin": {"developer": "balanced", "architect": {"model": "opus", "effort": "medium"}}}
json.dump(c, open(sys.argv[1], "w"), indent=2)
PYCFG
  eval "$(resolve_model developer claude-code medium env XL)"
  [ "$MODEL_TIER" = "balanced" ] && [ "$MODEL_NAME" = "sonnet" ] && [ "$MODEL_SOURCE" = "pin" ]
  eval "$(resolve_model architect claude-code medium env)"
  [ "$MODEL_NAME" = "opus" ] && [ "$MODEL_EFFORT" = "medium" ] && [ "$MODEL_SOURCE" = "pin" ]
  eval "$(python3 "$SKILL_DIR/scripts/resolve_model.py" --role developer --provider claude-code --level medium --size XL --retry --repo-config "$CONFIG" --format env)"
  [ "$MODEL_TIER" = "max" ] && [ "$MODEL_SOURCE" = "retry" ]
  T3=$(task_add "Tricky concurrency fix" L --model strong --effort xhigh --proof tests/LockTest.php -- src/lock.py tests/LockTest.php)
  grep -qx 'model: strong' "$(task_path "$T3")"
  task_list | grep -q "$T3 Tricky concurrency fix (L → strong"
  eval "$(LEVEL=medium task_model "$T3")"
  [ "$MODEL_TIER" = "strong" ] && [ "$MODEL_EFFORT" = "xhigh" ] && [ "$MODEL_SOURCE" = "task" ]
  eval "$(resolve_model developer claude-code medium env M sonnet low)"
  [ "$MODEL_NAME" = "sonnet" ] && [ "$MODEL_EFFORT" = "low" ] && [ "$MODEL_SOURCE" = "task" ]
  if resolve_model developer claude-code medium env M "" "" >/dev/null && python3 - "$CONFIG" <<'PYCFG'
import json, sys
c = json.load(open(sys.argv[1])); c["modelsOverride"] = {"pin": {"developer": {"tier": "huge"}}}
json.dump(c, open(sys.argv[1], "w"), indent=2)
PYCFG
  then
    if resolve_model developer claude-code medium env M >/dev/null 2>&1; then
      echo "Expected an unknown pinned tier to fail" >&2
      exit 1
    fi
  fi
  python3 - "$CONFIG" <<'PYCFG'
import json, sys
c = json.load(open(sys.argv[1])); c["modelsOverride"] = {}
json.dump(c, open(sys.argv[1], "w"), indent=2)
PYCFG

  # 22. task_lint catches cycles and superseded decisions
  TASK2=$(task_path T2)
  sed 's/^needs: \[\]$/needs: [T2]/' "$TASK1" > "$TASK1.tmp" && mv "$TASK1.tmp" "$TASK1"
  D6=$(decision_add "Retry policy shape" "value object" "" owner)
  decision_supersede "$D4" "$D6" >/dev/null
  LINT=$(task_lint || true)
  printf '%s\n' "$LINT" | grep -q 'dependency cycle: T1 -> T2 -> T1'
  printf '%s\n' "$LINT" | grep -q "cites $D4, superseded by $D6"
  [ -f "$TASK2" ]
  [ -z "$(git -C "$TMP" status --porcelain --ignored=no -- .spec-flow)" ]

  # 23. versions: new workspaces and tickets carry the version; old workspaces migrate; newer ones refuse old skills
  V=$(spec_version)
  [ "$V" = "$(tr -d '[:space:]' < "$SCRIPT_DIR/../VERSION")" ]
  [ "$(cfg_get specFlowVersion)" = "$V" ]
  grep -qx "flowVersion: $V" "$SPEC"
  python3 - "$CONFIG" <<'PYCFG'
import json, sys
c = json.load(open(sys.argv[1]))
c.pop("specFlowVersion")
c["brownfield"]["rules"] = ["Never add new methods to OrderService."]
c["commands"].update(singleTest="uv run pytest -q -k ", verify="just test")
json.dump(c, open(sys.argv[1], "w"), indent=2)
PYCFG
  resolve_spec "$ID" 2>"$TMP/check.err"
  grep -q 'migrations pending (2.1.0): run spec_upgrade' "$TMP/check.err"
  DRY=$(spec_upgrade)
  printf '%s\n' "$DRY" | grep -qF "would apply: commands.singleTest: 'uv run pytest -q -k ' -> 'uv run pytest --junitxml={junit} -q -k '"
  printf '%s\n' "$DRY" | grep -q "would apply: move 1 config.json brownfield.rules"
  printf '%s\n' "$DRY" | grep -q "todo (owner): commands.verify ('just test')"
  [ "$(cfg_get specFlowVersion none)" = "none" ]
  [ "$(cfg_get commands.singleTest)" = "uv run pytest -q -k " ]
  spec_upgrade --apply >/dev/null 2>&1
  [ "$(cfg_get specFlowVersion)" = "$V" ]
  [ "$(cfg_get commands.singleTest)" = "uv run pytest --junitxml={junit} -q -k " ]
  [ "$(cfg_get brownfield.rules none)" = "none" ]
  [ -f "$(rules_dir)/never-add-new-methods-to.md" ]
  spec_upgrade | grep -q '0 migrations'
  resolve_spec "$ID" 2>"$TMP/check.err"
  [ ! -s "$TMP/check.err" ]
  python3 - "$CONFIG" "$V" <<'PYCFG'
import json, sys
c = json.load(open(sys.argv[1]))
major, minor, patch = (int(x) for x in sys.argv[2].split("."))
c["specFlowVersion"] = f"{major}.{minor + 1}.0"
json.dump(c, open(sys.argv[1], "w"), indent=2)
PYCFG
  if resolve_spec "$ID" 2>"$TMP/check.err"; then
    echo "Expected an older skill to refuse a newer workspace" >&2
    exit 1
  fi
  grep -q 'install-spec-flow.sh' "$TMP/check.err"
  if spec_upgrade --apply >/dev/null 2>&1; then
    echo "Expected spec_upgrade to refuse a newer workspace" >&2
    exit 1
  fi
  python3 - "$CONFIG" "$V" <<'PYCFG'
import json, sys
c = json.load(open(sys.argv[1]))
major, minor, patch = (int(x) for x in sys.argv[2].split("."))
c["specFlowVersion"] = f"{major}.{minor}.{patch + 1}"
json.dump(c, open(sys.argv[1], "w"), indent=2)
PYCFG
  resolve_spec "$ID" 2>"$TMP/check.err"
  grep -q '^warning: ' "$TMP/check.err"

  # 24. a newer spec-flow in the source checkout on this machine warns that the install is stale
  python3 - "$CONFIG" "$V" <<'PYCFG'
import json, sys
c = json.load(open(sys.argv[1])); c["specFlowVersion"] = sys.argv[2]
json.dump(c, open(sys.argv[1], "w"), indent=2)
PYCFG
  echo "9.0.0" > "$TMP/SOURCE_VERSION"
  SPEC_FLOW_SOURCE_VERSION="$TMP/SOURCE_VERSION" resolve_spec "$ID" 2>"$TMP/check.err"
  grep -q "dotfiles have spec-flow 9.0.0, installed is $V" "$TMP/check.err"
  echo "$V" > "$TMP/SOURCE_VERSION"
  SPEC_FLOW_SOURCE_VERSION="$TMP/SOURCE_VERSION" resolve_spec "$ID" 2>"$TMP/check.err"
  [ ! -s "$TMP/check.err" ]
)

# 25. engine: every move goes through specflow, which checks files, git and telemetry
E="$ENGINE_TMP/repo"
mkdir -p "$E"
git -C "$E" init -q
git -C "$E" config user.email "test@example.com"
git -C "$E" config user.name "Test User"
echo "initial" > "$E/README.md"
git -C "$E" add README.md
git -C "$E" commit -qm "init"
(
  cd "$E"
  export SPEC_NO_OPEN=1
  . "$FLOW"
  init_repo
  open_ticket "Retry webhooks" >/dev/null
  resolve_spec
  RUNNER="$ENGINE_TMP/runner.py"
  cat > "$RUNNER" <<'PYRUN'
import sys
from pathlib import Path
ok = Path("src/feature.txt").exists()
case = '<testcase classname="tests.test_feature" name="test_retry">' + ("" if ok else '<failure message="x"/>') + "</testcase>"
Path(sys.argv[1]).write_text("<testsuites><testsuite name='s'>" + case + "</testsuite></testsuites>")
sys.exit(0 if ok else 1)
PYRUN
  python3 - "$CONFIG" "$RUNNER" <<'PYCFG'
import json, sys
cfg = json.load(open(sys.argv[1]))
cfg["commands"]["verify"] = "python3 " + sys.argv[2] + " {junit}"
json.dump(cfg, open(sys.argv[1], "w"), indent=2)
PYCFG

  # no declared move new → researcher; refused moves exit 1 and change nothing
  if advance researcher >/dev/null; then echo "Expected new → researcher to be refused" >&2; exit 1; fi
  OUT=$(advance analyst --quiet 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q 'new → analyst'
  [ -f "$TDIR/transitions.jsonl" ]
  OUT=$(advance researcher || true)
  printf '%s\n' "$OUT" | grep -q 'still says (do doprecyzowania)'
  printf '%s\n' "$OUT" | grep -q 'acceptance_criteria: ## Goal Anchor has no acceptance criteria'
  printf '%s\n' "$OUT" | grep -q 'Nothing moved'
  grep -qx 'step: analyst' "$SPEC"

  python3 - "$SPEC" <<'PYSPEC'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("- **Gotowe:** (do doprecyzowania)", "- **Gotowe:**\n  - [ ] AC1 — a failed webhook is retried")
s = s.replace("- **Poza zakresem:** (do doprecyzowania)", "- **Poza zakresem:** admin UI")
open(p, "w").write(s)
PYSPEC
  open_note analyst hard "Analyst"
  B=$(mktemp)
  echo "Anchor pinned." > "$B"
  set_section "$(note analyst)" Feedback "$B"
  OUT=$(advance researcher --note "anchor pinned")
  printf '%s\n' "$OUT" | grep -q 'analyst → researcher: anchor pinned'
  printf '%s\n' "$OUT" | grep -q '^Now: researcher — /spec-researcher'
  printf '%s\n' "$OUT" | grep -q 'AC1 — a failed webhook is retried'

  # a raw bump is drift: the engine refuses until the owner's reason is adopted
  bump architect doing "skipped research" 2>"$ENGINE_TMP/bump.err"
  grep -q 'use advance' "$ENGINE_TMP/bump.err"
  OUT=$(advance developer || true)
  printf '%s\n' "$OUT" | grep -q 'changed outside the engine'
  OUT=$(spec_adopt --reason "owner skipped research" 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q 'engine now at architect/doing'

  open_note architect hard "Architect"
  set_section "$(note architect)" Feedback "$B"
  OUT=$(advance developer 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q 'tasks_exist: no task files'
  task_add "Feature file" S --proof tests/test_feature.py -- src/feature.txt >/dev/null
  OUT=$(advance developer 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q '^  T1 (S) Feature file'

  # developer → qa: every task done, and in step-by-step the owner's word for each
  OUT=$(advance qa 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q 'tasks_done: T1 is todo'
  task_set T1 doing >/dev/null
  mkdir -p src
  echo f > src/feature.txt
  task_set T1 done "feature file" >/dev/null
  OUT=$(advance qa 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q 'no owner checkpoint recorded for T1'
  if approve T1 2>/dev/null; then echo "Expected approve without the owner's words to fail" >&2; exit 1; fi
  approve T1 "ok, dalej" >/dev/null
  # lint runs on the tree as it is: a finding blocks the move
  python3 - "$CONFIG" <<'PYCFG'
import json, sys
cfg = json.load(open(sys.argv[1]))
cfg["commands"]["lint"] = "test ! -f src/lint-bad.txt || { echo 'src/lint-bad.txt: unsorted imports'; exit 1; }"
json.dump(cfg, open(sys.argv[1], "w"), indent=2)
PYCFG
  touch src/lint-bad.txt
  OUT=$(advance qa 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q 'lint_green: `test ! -f src/lint-bad.txt'
  printf '%s\n' "$OUT" | grep -q 'src/lint-bad.txt: unsorted imports'
  rm src/lint-bad.txt
  advance qa --quiet >/dev/null

  # qa → done is measured: a verify run on this exact tree, every AC linked to a passing test
  OUT=$(advance done || true)
  printf '%s\n' "$OUT" | grep -q 'tests_green: no recorded verify run'
  printf '%s\n' "$OUT" | grep -q 'AC1: no proof linked'
  run_tests verify >/dev/null
  if prove AC1 nonexistent 2>/dev/null; then echo "Expected an unknown test id to be refused" >&2; exit 1; fi
  OUT=$(prove AC1 test_retry 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q 'AC1 ← tests.test_feature::test_retry'
  echo extra > src/extra.txt
  OUT=$(advance "done" --dry-run || true)
  printf '%s\n' "$OUT" | grep -q 'the tree is now'
  printf '%s\n' "$OUT" | grep -q 'passed on an older tree'
  rm src/extra.txt
  if advance developer >/dev/null; then echo "Expected a move back without --reason to be refused" >&2; exit 1; fi
  advance "done" --quiet >/dev/null
  grep -q '^  - \[x\] AC1 — a failed webhook is retried' "$SPEC"
  grep -qx 'step: done' "$SPEC"

  OUT=$(advance closed 2>&1 || true)
  printf '%s\n' "$OUT" | grep -q 'has no ## Shipped'
  printf '\n## Shipped\n\nsrc/feature.txt; verify green.\n' >> "$SPEC"
  advance closed --quiet >/dev/null
  grep -qx 'status: done' "$SPEC"
  grep -A3 '^## Done' "$BOARD" | grep -qF "\`$ID\` Retry webhooks"
  [ "$(grep -c '"type":"advance"' "$TDIR/transitions.jsonl")" -eq 6 ]
  grep -q '"kind":"verify"' "$(telemetry_dir)/runs.jsonl"
  rm -f "$B"
)

echo "flow.test.sh: all checks passed"
