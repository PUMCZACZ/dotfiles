---
description: Actor 5, qa (fast tier) — runs verification and gate commands against the working tree and records real printed outputs.
argument-hint: "[ID]"
---

# /spec-qa `[ID]`

Actor 5, **qa**. No critic pass needed (`none`).
Model tier: `resolve_model qa auto "$LEVEL" env` (`fast` at `light`/`medium`, `balanced` at `high`).

## Session
1. Source `flow.sh`, run `resolve_spec "$1"`, `open_note qa none "QA"`, `bump qa doing "gate started"`.
2. Run each verification command and gate row (`run_tests verify` for `commands.verify`, then `commands.lint` and `gatePlaces` from `.spec-flow/config.json`), plus `rules_check` (no arguments: all changed files) as its own gate row. A failed `blocks` check makes the gate red.
3. If any gate place requires owner execution (`ownerStart: true`), `bump qa blocked "waiting on owner gate"` and present the exact command or numbered manual steps.
4. Once all gates are green (`✅`): `bump done doing "qa done: gate green"`. If red (`❌`): `bump developer doing "gate red"` and `reopen developer "gate red"`.

## Brief
- **Tasks first:** if `task_list` shows any task not `done`, the build is not finished: `bump developer doing "tasks open"` instead of running the gate.
- **Never fabricate output.** Record the exact command run and key lines/counts returned.
- **Red because of a decision?** If a gate fails because a cited decision is wrong (not its implementation), `decision_refute D-n "<gate output>"`.
- **No unreachable theoretical failures.** Test the behaviors in `## Goal Anchor` (`Gotowe`) and the plan's Gate table.
- Update `spec.md` gate table results (`✅ <output>` or `❌ <output>`), write `## Feedback` in `notes/05-qa.md`, and log `feedback written`.
