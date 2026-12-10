---
description: Run a fresh read-only critic (hard or balanced) on the active actor's note or diff, strictly enforcing the Reachability Rule and rigor level.
argument-hint: "[ID] [hard|balanced]"
---

# /spec-critic `[ID] [hard|balanced]`

Runs a fresh read-only critic on the current actor's note (or code diff for `developer`) using `references/critic.md`.

## Steps
1. Source `flow.sh` and run `resolve_spec "$1"`.
2. Determine strength (`$2` or `hard` for architect/analyst/researcher, `balanced` for developer) and resolve model via `resolve_model critic auto "$LEVEL" env` (or `reviewer` for developer).
3. Hand the fresh read-only agent **only file paths** (never chat reasoning):
   - `$SPEC` (with `## Rules`), `$TDIR/summary.md`, the actor's note, `$CONFIG` (`rigor`), and `references/critic.md`. For `developer`, also the output of `rules_for` and `rules_check` (files actually changed). Each failed check is a finding at the rule's severity, citing the rule id and the location it printed.
4. Instruct the critic to enforce:
   - **Reachability Rule:** Every edge case MUST trace a concrete path from an entry point (`path:line`). No theoretical/unreachable noise.
   - **Rigor `$RIGOR`:** Match `pragmatic` / `standard` / `strict` boundaries.
   - **Code Shape & Goal Anchor:** Verify single responsibility and alignment with `## Goal Anchor`.
5. Settle findings in `## Critique` (fix valid issues, refuse unreachable ones with `not reachable: <guard path:line>`, or ask owner if a decision is needed: `decision_find` first, `decision_ask` in `autopilot`). When a finding traces to a cited decision rather than to the code applying it, `decision_refute D-n "<finding, path:line>"`.
