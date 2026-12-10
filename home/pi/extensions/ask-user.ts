import { Type } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function askUser(pi: ExtensionAPI): void {
  pi.registerTool({
    name: "ask_user",
    label: "Ask user",
    description: "Ask the user for missing context or a decision using choices, with an option to enter a custom answer.",
    promptGuidelines: ["When a material decision cannot be inferred, use ask_user with concise choices and continue independent work where possible."],
    parameters: Type.Object({
      question: Type.String({ minLength: 1 }),
      options: Type.Array(Type.String({ minLength: 1 }), { minItems: 2, maxItems: 4 }),
    }),
    async execute(_id, params, _signal, _update, ctx) {
      if (!ctx.hasUI) return { content: [{ type: "text", text: "Cannot ask: no interactive UI is available." }], isError: true };
      const custom = "Other (enter your answer)";
      const selected = await ctx.ui.select(params.question, [...params.options, custom]);
      if (selected === undefined) return { content: [{ type: "text", text: "Question cancelled; no answer was selected." }] };
      if (selected !== custom) return { content: [{ type: "text", text: selected }] };
      const answer = await ctx.ui.input(params.question, "Your answer");
      return { content: [{ type: "text", text: answer === undefined ? "Question cancelled; no answer was entered." : answer }] };
    },
  });
}
