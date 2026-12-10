import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { Type } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

function specFlowRepo(cwd: string): string | undefined {
  for (let dir = cwd; ; dir = dirname(dir)) {
    if (existsSync(join(dir, ".spec-flow", "config.json"))) return dir;
    if (dirname(dir) === dir) return undefined;
  }
}

function ledgerScript(repo: string): string | undefined {
  const candidates = [
    process.env.SPEC_FLOW_DECISIONS,
    join(repo, ".spec-flow", "skill", "scripts", "decisions.py"),
    join(homedir(), ".agents", "skills", "spec-flow", "scripts", "decisions.py"),
  ];
  return candidates.find(path => path !== undefined && existsSync(path));
}

// Without a UI (headless or long autopilot runs), a spec-flow repo keeps the question as an open
// ledger entry for the owner instead of failing, so the agent can carry on with independent work.
function recordOpenQuestion(cwd: string, question: string, options: string[]): string | undefined {
  const repo = specFlowRepo(cwd);
  const script = repo && ledgerScript(repo);
  if (!repo || !script) return undefined;
  const id = execFileSync("python3", [script, "--file", join(repo, ".spec-flow", "decisions.jsonl"), "ask", "--question", question, "--source", "ask_user", "--", ...options], { encoding: "utf8" }).trim();
  return `No interactive UI: recorded as open decision ${id} for the owner. Continue with work that does not depend on it and mark dependent steps "waits #${id}".`;
}

export default function askUser(pi: ExtensionAPI): void {
  pi.registerTool({
    name: "ask_user",
    label: "Ask user",
    description: "Ask the user for missing context or a decision using choices, with an option to enter a custom answer.",
    promptGuidelines: [
      "When a material decision cannot be inferred, use ask_user with concise choices and continue independent work where possible.",
      "In a repo with .spec-flow/, look the question up in the decision ledger first (decision_find in spec-flow's flow.sh) and ask only when it has no answer.",
    ],
    parameters: Type.Object({
      question: Type.String({ minLength: 1 }),
      options: Type.Array(Type.String({ minLength: 1 }), { minItems: 2, maxItems: 4 }),
    }),
    async execute(_id, params, _signal, _update, ctx) {
      if (!ctx.hasUI) {
        const recorded = recordOpenQuestion(ctx.cwd, params.question, params.options);
        if (recorded) return { content: [{ type: "text", text: recorded }] };
        return { content: [{ type: "text", text: "Cannot ask: no interactive UI is available." }], isError: true };
      }
      const custom = "Other (enter your answer)";
      const selected = await ctx.ui.select(params.question, [...params.options, custom]);
      if (selected === undefined) return { content: [{ type: "text", text: "Question cancelled; no answer was selected." }] };
      if (selected !== custom) return { content: [{ type: "text", text: selected }] };
      const answer = await ctx.ui.input(params.question, "Your answer");
      return { content: [{ type: "text", text: answer === undefined ? "Question cancelled; no answer was entered." : answer }] };
    },
  });
}
