---
description: Actor 1, the analyst — pins the Goal Anchor (North Star: purpose, observable Done, Out of scope) so the objective never drifts.
argument-hint: "[ID]"
---

# /spec-analyst `[ID]`

Actor 1, the **analyst** (`medium` and `high`; skipped at `light` where Architect acts as planner).
Model tier: `resolve_model analyst auto "$LEVEL" env` (`fast` at `medium`, `balanced` at `high`).

## Session
1. Source `flow.sh`, run `resolve_spec "$1"`, `open_note analyst hard "Analyst — why"`, `advance analyst` (enters the ticket or resumes it and prints the brief for this step).
2. Follow the **Brief** below.
3. After Feedback: `advance researcher --note "<one line>"`. If `advance` refuses, it prints each failed check with its `Fix:`; do those and run it again. Never move a ticket with `bump`. At `medium`, continue straight to `/spec-researcher $ID` in the same run.

## Brief
Your sole job is to lock down the **Goal Anchor (North Star)** cleanly and concisely—do NOT design implementation or flood the owner with technical questions.

### Work
In `notes/01-analyst.md` (`## Work`), answer in plain product terms:
1. **Cel (1 sentence):** What problem is solved and for whom?
2. **Gotowe (2–4 acceptance criteria):** Concrete behaviors a user or test can observe, one line each under `**Gotowe:**` in `## Goal Anchor`, numbered so the gate can prove them: `  - [ ] AC1 — <behaviour>` (`references/workflow.md`).
3. **Poza zakresem (Out of scope):** Explicit exclusions so later steps do not creep.
4. **Level check:** Confirm `light` / `medium` / `high` against genuine tripwires (`references/levels.md`). Routine routes/queues stay `medium` under `pragmatic` rigor.

### Clarify
Only ask if the core **Goal** or **Out of scope** is genuinely ambiguous (max 2–3 crisp questions). If clear, write `nothing to ask: goal anchor clear from brief` and move on.

### Critique
- At `light`/`medium`: `critique: none at $LEVEL` (checked once at Architect).
- At `high`: run 1 `fast`/`strong` critic pass focusing strictly on ambiguous *Done* or missing *Out of scope*.

### Feedback
Write `## Feedback` in `01-analyst.md`, update `## Goal Anchor` in `spec.md`, update `## Why` and `## What` in `summary.md`, and log `feedback written`.
