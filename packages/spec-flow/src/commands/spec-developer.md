---
description: Actor 4, the developer — builds Code Shape step-by-step (default checkpoint per small step for brownfield safety) or in autopilot with fresh reviewer rounds.
argument-hint: "[ID] [step-by-step|autopilot]"
---

# /spec-developer `[ID] [step-by-step|autopilot]`

Actor 4, the **developer**.
Model tier: `resolve_model developer auto "$LEVEL" env` (`balanced` default, `strong` at `high`, `max` via `--retry` on 2nd failed round). Reviewer: `resolve_model reviewer auto "$LEVEL" env`.

## Session
1. Source `flow.sh`, run `resolve_spec "$1"`, `open_note developer balanced "Developer"`, `advance developer` (prints the ready tasks and what QA will need).
2. If `step-by-step` or `autopilot` was passed explicitly, run `set_build_mode`.
3. Follow `references/build-cycle.md` for the active `$BUILD_MODE`.
4. After all steps & checks pass: `advance qa --note "<one line>"`. It refuses while a task is not done, while a done task has no owner checkpoint (`step-by-step`), or while `commands.lint` or `rules_check` fails. If `advance` refuses, it prints each failed check with its `Fix:`; do those and run it again. Never move a ticket with `bump`.

## Brief
Always obey `## Goal Anchor`, `## Code Shape`, and `## Rules` in `spec.md` (only the rules pinned for this ticket; open `<rulesDir>/<id>.md` when a statement is unclear). If a step must touch a file outside Code Shape, run `rules_for <that path>` and follow any extra rule it returns.
- **Single responsibility per class/action:** Never combine 5–6 unrelated methods into one `Service` class, even if legacy files nearby do so.
- **Keep scope tight:** Implement only what is in the current step / plan.

### In `step-by-step` Mode (Default)
1. Pick the next task from `task_ready` (no tasks yet: the next unticked step in `## Plan`), run `task_set T<n> doing`, and read the task file (`task_path T<n>`): its Goal, Decisions, Rules and files are your whole brief. Use `task_model T<n>` as the developer model.
2. Implement **only that 1 task** (its files) + its proof test (verify the test fails before/without the new behavior, then passes).
3. Run tests through `run_tests single <filter>` (never `commands.singleTest` directly: it records which tests caught you), then `commands.lint` and `rules_check` on the files of this step. Fix every failed `blocks` check before going on; report `should` failures. Before the first task, run `run_tests verify` once as the baseline.
4. Record the decisions the step relied on: `decision_cite "step N" <D-n...>` (ids from the step line in `## Plan`). If a cited decision itself caused a failure, `decision_refute D-n "<what broke>"` and raise it at the checkpoint instead of working around it.
5. Close the task with `task_set T<n> done "<one line>"` (ticks it in `## Plan`), log a concise summary in `notes/04-developer.md` (`## Work`), and **STOP for an Owner Code Checkpoint**:
   - **Goal Anchor:** 1-line reminder of the goal.
   - **Step X/N complete:** clickable links (`file://...`) with **1 sentence per class/file** describing its single responsibility.
   - **Checks:** exact test, lint and `rules_check` commands run and observed results.
   - **Next:** 1-line preview of Step X+1. Ask whether to continue, adjust the code, or switch to `autopilot`.
   - When the owner says go on, record their words before the next task: `approve T<n> "<what they said>"`. Never approve on the owner's behalf.

### In `autopilot` Mode
1. Implement all tasks, taking them from `task_ready` until it returns none (`task_set` around each). In `subagents` mode, start every ready task in parallel on `task_model T<n>`, handing each only its task file path and `spec.md`. Cite decisions and record catches per step as above. A task that `waits` on an open decision is not ready until it is answered; a new question goes through `decision_find`, then `decision_ask` (never a blocking chat question while independent steps remain).
2. Run the fresh reviewer cycle (`snap` full diff on Round 1, `snap` delta diff on Round 2+; cap 3 rounds, or 2 at `light`), checking `## Rules` + `rules_for` on the changed files + Reachability Rule (`references/critic.md`).
3. Run `run_tests verify`, `commands.lint` and `rules_check` (no arguments: all changed files).
4. `tasks_approved` applies only to `step-by-step`; in `autopilot` the reviewer rounds stand in for it.

### Acceptance criteria
When the test that shows an AC exists and ran through `run_tests`, link it: `prove AC<n> <test id>` (`prove` alone lists every criterion and its proof). QA cannot pass `done` with an unproven criterion.

### Commit / Push
Follow `defaults.autoCommit` and `defaults.autoPush` in `.spec-flow/config.json` (both `false` by default — do not commit or push without config flag or explicit owner request).

### Feedback
Write `## Feedback` in `04-developer.md` summarizing landed classes, tests run, and any review findings, and log `feedback written`.
