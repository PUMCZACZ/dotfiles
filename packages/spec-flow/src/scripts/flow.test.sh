#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
FLOW="$SCRIPT_DIR/flow.sh"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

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
)

echo "flow.test.sh: all checks passed"
