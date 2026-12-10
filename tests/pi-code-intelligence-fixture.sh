#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd -P)"
fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
# shellcheck disable=SC2016 # Literal PHP source, $name must not expand.
printf '%s\n' '<?php class Sample { function greet($name) { return $name; } }' > "$fixture/sample.php"
printf '%s\n' 'class Sample { void Greet() {} }' > "$fixture/Sample.cs"
cat > "$fixture/probe.ts" <<'TS'
import assert from "node:assert/strict";
import codeSearch from "CODE_SEARCH";
import askUser from "ASK_USER";
export default function(pi) {
  pi.registerCommand("code-intelligence-test", { description: "offline test", handler: async (_args, ctx) => {
    const tools = {};
    const registry = { registerTool: tool => tools[tool.name] = tool };
    codeSearch(registry); askUser(registry);
    const context = { cwd: "FIXTURE", hasUI: true, ui: { select: async () => "A", input: async () => "custom" } };
    for (const language of ["php", "csharp"]) {
      const result = await tools.code_search.execute("id", { language, pattern: "class $NAME { $$$ }" }, undefined, undefined, context);
      assert.equal(result.isError, undefined, JSON.stringify(result));
      assert.equal(JSON.parse(result.content[0].text).matches.length, 1);
    }
    const none = await tools.code_search.execute("id", {language:"csharp", pattern:"class Absent { $$$ }"}, undefined, undefined, context);
    assert.equal(JSON.parse(none.content[0].text).matches.length, 0);
    const invalid = await tools.code_search.execute("id", {language:"invalid", pattern:"foo"}, undefined, undefined, context);
    assert.equal(invalid.isError, true);
    const params = {question:"Choose", options:["A", "B"]};
    assert.equal((await tools.ask_user.execute("id", params, undefined, undefined, context)).content[0].text, "A");
    context.ui.select = async () => "Other (enter your answer)";
    assert.equal((await tools.ask_user.execute("id", params, undefined, undefined, context)).content[0].text, "custom");
    context.ui.select = async () => undefined;
    assert.match((await tools.ask_user.execute("id", params, undefined, undefined, context)).content[0].text, /cancelled/);
    context.hasUI = false;
    assert.equal((await tools.ask_user.execute("id", params, undefined, undefined, context)).isError, true);
    const fs = await import("node:fs");
    fs.mkdirSync("FIXTURE/.spec-flow", { recursive: true });
    fs.writeFileSync("FIXTURE/.spec-flow/config.json", "{}");
    context.cwd = "FIXTURE/src";
    fs.mkdirSync(context.cwd, { recursive: true });
    const recorded = await tools.ask_user.execute("id", params, undefined, undefined, context);
    assert.equal(recorded.isError, undefined, JSON.stringify(recorded));
    assert.match(recorded.content[0].text, /open decision D-1/);
    assert.match(fs.readFileSync("FIXTURE/.spec-flow/decisions.jsonl", "utf8"), /"question": "Choose", "options": \["A", "B"\]/);
    ctx.ui.notify("CODE_INTELLIGENCE_PASS", "info");
  }});
}
TS
python3 - "$fixture/probe.ts" "$root" "$fixture" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1]); s = p.read_text(); s = s.replace('CODE_SEARCH', sys.argv[2] + '/home/pi/extensions/code-search.ts').replace('ASK_USER', sys.argv[2] + '/home/pi/extensions/ask-user.ts').replace('FIXTURE', sys.argv[3]); p.write_text(s)
PY
python3 - "$fixture" "$root/packages/spec-flow/src/scripts/decisions.py" <<'PYTEST'
import json, os, subprocess, sys
root = sys.argv[1]
env = dict(os.environ, HOME=root, PI_CODING_AGENT_DIR=root + '/agent', PI_OFFLINE='1', SPEC_FLOW_DECISIONS=sys.argv[2])
p = subprocess.Popen(['pi', '--no-extensions', '--extension', root + '/probe.ts', '--no-skills', '--no-prompt-templates', '--no-themes', '--no-context-files', '--mode', 'rpc', '--no-session'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
import select, time
p.stdin.write(json.dumps({'type': 'prompt', 'message': '/code-intelligence-test'}) + '\n'); p.stdin.flush()
out = ''
deadline = time.monotonic() + 30
while time.monotonic() < deadline and p.poll() is None:
    ready, _, _ = select.select([p.stdout], [], [], 1)
    if ready:
        line = p.stdout.readline()
        out += line
        if 'CODE_INTELLIGENCE_PASS' in line: break
p.terminate()
_, err = p.communicate(timeout=5)
if 'CODE_INTELLIGENCE_PASS' not in out:
    raise SystemExit('Pi fixture failed: ' + out + err)
print('Pi code intelligence fixture passed')
PYTEST
