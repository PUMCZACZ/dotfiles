---
description: Main spec-flow orchestrator — initializes .spec-flow/ if needed, pins Goal Anchor, routes models per role, generates visual HTML brief, and runs step-by-step or autopilot execution through close.
argument-hint: "[fix|continue] [ID | title] [light|medium|high] [pragmatic|standard|strict] [step-by-step|autopilot] [session|subagents]"
---

# /spec `[fix|continue] [ID | title] [light|medium|high] [pragmatic|standard|strict] [step-by-step|autopilot] [session|subagents]`

Finds or opens a spec in `.spec-flow/`, resolves its active actor from files (`next_actor`), routes models via `resolve_model`, and drives the flow cleanly with a pinned **Goal Anchor**, visual **HTML Brief**, and **`step-by-step`** brownfield checkpoints (unless `autopilot` is active).

## Steps

1. **Source `flow.sh` and inspect config:**
   ```bash
   FLOW=$(git rev-parse --show-toplevel 2>/dev/null)/.spec-flow/skill/scripts/flow.sh
   [ -f "$FLOW" ] || FLOW=~/.agents/skills/spec-flow/scripts/flow.sh
   [ -f "$FLOW" ] || FLOW=~/.claude/skills/spec-flow/scripts/flow.sh
   . "$FLOW"
   [ -f "$CONFIG" ] || /spec-board init
   ```
   If sourcing or `resolve_spec` prints a version error (installed spec-flow older than this workspace), stop and give the owner the update command it printed. If it notes pending migrations, show `spec_upgrade` (dry run) and offer `spec_upgrade --apply` before continuing.
   Read `.spec-flow/config.json` (`hook`) for repo defaults and commands. Repo rules are not read here: each ticket pins its own in `## Rules` (`references/rules.md`).

2. **Parse arguments:**
   - Leading `fix` or `continue` sets `KIND` (`change` default).
   - Bare keywords outside the quoted title:
     - Level: `light | medium | high`
     - Rigor: `pragmatic | standard | strict`
     - Build mode: `step-by-step | autopilot`
     - Execution mode: `session | subagents`
   - ID (`^[A-Z]{2,5}-[0-9]+$`): calls `resolve_spec "$ID"`.
   - No ID and no title: calls `resolve_spec` (the open ticket on current branch).
   - New brief/title: classify `level` (`references/levels.md` — routine routes/queues stay `medium` under `pragmatic` rigor!) and open via `/spec-new`.

3. **Detect next actor (`next_actor`, then `spec_status` for what the next move still needs):**
   - Print a 1-line header: `<ID> | spec-flow <spec_version> | level=<LEVEL> | rigor=<RIGOR> | build=<BUILD_MODE> | next=<NEXT>` plus the **Goal Anchor** summary, and repeat any version warning from `resolve_spec` to the owner.
   - If `$SPEC` has `status: blocked` and either `brief_answers` prints answers, a finished `brief_wait` task returned them, or the user's message answers the questions or checkpoint (including pasted answers from `brief.html`), record the answers into `## Clarify` / `summary.md` (`## Decisions`), run `brief_answers --consume`, log *clarify answered*, `advance $STEP` (resumes from blocked and prints the brief), and continue!

4. **Execute the actor:**
   - Follow `/spec-$NEXT` using `resolve_model <role> auto "$LEVEL" env`.
   - In `subagents` mode, pass the actor's command file + paths (never chat reasoning) to a subagent on the resolved model tier.
   - At **Analyst + Researcher** (`medium`), keep discovery fast: pin the **Goal Anchor**, map real reachable call paths (`path:line`), and advance straight into **Architect** in the same run unless a blocking ambiguity stops you.
   - At **Architect**, define **Code Shape** and write it as task files (`task_add`, `references/tasks.md`), write `brief.json` (short text, Mermaid diagrams), run `render_brief` until it prints no lint warnings, start `brief_wait` so the owner's **Wyślij do agenta** wakes this session (`references/decision-briefs.md` §6), and **STOP**.
   - At **Developer**, take tasks from `task_ready` and follow `BUILD_MODE` (`step-by-step` default = pause after each small step with file links, 1-line responsibility per class, and test output; `autopilot` = run all steps + fresh reviewer cycle).
   - At **QA**, run real gate commands (`commands.verify`, `gatePlaces`) and record actual printed output.
   - At **Close**, run `/spec-close $ID`.

5. **Compact / Resume boundary (`session` mode):**
   - When a phase stops cleanly (e.g., waiting on `brief.html` answers, a `step-by-step` code checkpoint, or end of `high` actor), state in 2 lines what was done, what is waiting, and what command resumes it (`/spec $ID`).
