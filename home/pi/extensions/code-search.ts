import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { Type } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const run = promisify(execFile);

export default function codeSearch(pi: ExtensionAPI): void {
  pi.registerTool({
    name: "code_search",
    label: "Tree-sitter search",
    description: "Search source code by syntax using ast-grep and Tree-sitter. Use $NAME for one syntax node and $$$ for multiple nodes. Respects ignore files by default.",
    parameters: Type.Object({
      language: Type.String({ description: "ast-grep language, for example php, csharp, typescript or python" }),
      pattern: Type.String({ minLength: 1, description: "Code pattern with optional ast-grep metavariables" }),
      path: Type.Optional(Type.String({ description: "File or directory relative to the current working directory; defaults to ." })),
    }),
    async execute(_id, params, signal, _update, ctx) {
      try {
        const result = await run("ast-grep", ["run", "--lang", params.language, "--pattern", params.pattern, "--json=compact", "--", params.path || "."], {
          cwd: ctx.cwd,
          signal,
          timeout: 30_000,
          maxBuffer: 2_000_000,
        });
        const matches = JSON.parse(result.stdout || "[]");
        return { content: [{ type: "text", text: JSON.stringify({ matches: matches.slice(0, 100), truncated: matches.length > 100 }) }] };
      } catch (error) {
        if (typeof error === "object" && error !== null && "code" in error && error.code === 1 && "stdout" in error && String(error.stdout).trim() === "[]") {
          return { content: [{ type: "text", text: JSON.stringify({ matches: [], truncated: false }) }] };
        }
        const message = error instanceof Error ? error.message : String(error);
        return { content: [{ type: "text", text: `Tree-sitter search failed: ${message}` }], isError: true };
      }
    },
  });
}
