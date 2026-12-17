---
description: Actor 3, the architect — designs Code Shape (1 responsibility per class), splits small steps, generates interactive brief.html, and validates decisions.
argument-hint: "[ID]"
---

# /spec-architect `[ID]`

Actor 3, the **architect** (validator & Code Shape designer; also acts as planner at `light`).
Model tier: `resolve_model architect auto "$LEVEL" env` (`balanced` at `light`/`medium`, `strong` at `high`). HTML brief formatting can use `resolve_model html_brief auto "$LEVEL" env` (`fast`).

## Session
1. Source `flow.sh`, run `resolve_spec "$1"`, `open_note architect hard "Architect — how"`, `advance architect` (at `light` this enters the ticket from `new`).
2. Follow the **Brief** below.
3. After generating `brief.html` with open decisions: block and wait as in **Clarify** below.
4. Once decisions are answered and settled: `advance developer --note "<one line>"`. It refuses until the tasks exist and lint, the brief's answers are recorded (`brief_answers --consume`) and every open question is a `waits:` of the task that needs it. If `advance` refuses, it prints each failed check with its `Fix:`; do those and run it again. Never move a ticket with `bump`.

## Brief
Keep the **Goal Anchor** visible at all times. Your job is to define **clean Code Shape**, break work into small reviewable steps, and present any real decisions visually via `brief.html`.

### Work
In `notes/03-architect.md` (`## Work`):
1. **Goal Anchor Check:** Re-state the 1-line Goal Anchor and confirm every part of the plan serves it.
2. **Code Shape (Brownfield Guard):** List every class/file to create or touch, organized into **Steps** (1–2 cohesive classes/files per step).
   - Enforce **1 responsibility per class/action**.
   - Re-pin rules for the final footprint: `pin_rules <every path in Code Shape>`, then obey every rule in `## Rules` (never bundle 5 unrelated methods into one `Service`). Name the rule ids a step must respect next to that step. Name the feature-map section this ticket changes (or the new one it adds) so close can update it.
3. **Before → After Flow:** Clear step-by-step flow of how the feature works before vs after.
4. **Decision Points (max 3–5):** Only genuine product/architecture choices where two reasonable options exist. Run `decision_find <key words> --path <affected path>` for each first (`references/decisions.md`): a decided answer becomes a **Default Assumption** citing its id (`#D-n`), an open one is not asked again. Routine defaults go into **Default Assumptions** and into the ledger (`decision_add ... agent <scope>`).
5. **Steps become tasks:** Write every step as a task file (`references/tasks.md`): `task_add "<title>" <S|M|L|XL> [--needs T1] [--decision D-3] [--waits D-4] --proof <test> -- <files...>`. One goal per task, its files, the ledger ids it relies on (`--decision`), open questions it cannot start without (`--waits`). Size by reasoning, not file count (`references/tasks.md`): a feature from existing patterns is `M` even across many files; `XL` only for genuinely new or risky design. Pin one task with `--model` only when it is harder than its size says. Run `task_lint` and fix every error. Tasks that change the same file get a `--needs` between them.
6. **Gate Table:** Concrete verification commands (`commands.singleTest`, `commands.verify`, `commands.lint`, and any `gatePlaces` from `config.json`).

### Critic Pass (Before Owner Sees Brief, if `level != light`)
- Run 1 fresh `critic` (`resolve_model critic auto "$LEVEL" env`) with `references/critic.md`.
- The critic **must apply `rigor` (`$RIGOR`) and the Reachability Rule** (no hypothetical edge cases blocked upstream by validation/HTTP/middleware).
- Settle findings in `## Critique`.

### Clarify (Visual HTML Brief)
1. Write `$TDIR/brief.json` following `references/decision-briefs.md` (Goal Anchor, Before/After flow, Code Shape + Steps, max 3–5 Decision Cards with concrete examples, and Default Assumptions). Explain flows with a Mermaid `flow.diagram` / `diagrams[]` instead of prose; keep every field to a line. Write only JSON, never HTML.
2. Run `render_brief`. Fix every `brief lint:` warning it prints in `brief.json` and render again until it is clean.
3. `spec_block "waiting on owner decisions in brief.html"`, then start `brief_wait` so the answers come back into this session by themselves (`references/decision-briefs.md` §6): in Claude Code as a background Bash task (`run_in_background: true`), in Antigravity/Codex as a long-running command you wait on; terminal agents that cannot be woken use `brief_wait --push auto` detached.
4. In chat, give a short 3-line pointer: the brief URL (`BRIEF_URL=` from stderr; the `file://` path if serving failed), how many decisions await, and that the owner picks in the browser and clicks **Wyślij do agenta** (no copy-paste needed). Then end the turn; do not poll.
5. When the answers arrive (the finished `brief_wait`, `brief_answers`, or answers pasted in chat), record their choices into `## Clarify`, `summary.md` (`## Decisions`) and the ledger (`decision_add "<question>" "<pick>" "<why>" owner <scope globs>`, or `decision_answer D-n` for an open one), use the ledger ids (`#D-n`) in the tasks (`task_add --decision`; for a task created before the answer, edit its `decisions:`/`waits:` and run `task_plan`), update `buildMode` if they toggled it in the brief (`set_build_mode`), then run `brief_answers --consume` and `advance architect` (resumes from blocked).

### Feedback
Write `## Code Shape` in `spec.md`, make sure `## Plan` has the task block (`task_plan`) and add the Gate table below it, update `summary.md` (`## How`, `## Decisions`), and log `feedback written`.
