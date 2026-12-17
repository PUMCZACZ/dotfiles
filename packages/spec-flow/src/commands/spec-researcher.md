---
description: Actor 2, the researcher (fast tier) — maps existing code, constraints, and real entry-to-handler call paths for reachability.
argument-hint: "[ID]"
---

# /spec-researcher `[ID]`

Actor 2, the **researcher** (`medium` and `high`).
Model tier: **always `fast`** (`resolve_model researcher auto "$LEVEL" env` — e.g., `flash` in Antigravity, `haiku` in Claude Code) so codebase exploration is quick and cheap.

## Session
1. Source `flow.sh`, run `resolve_spec "$1"`, `open_note researcher hard "Researcher — what"`, `advance researcher`.
2. Follow the **Brief** below (delegate to a `fast` subagent when running in `subagents` mode).
3. After Feedback: `advance architect --note "<one line>"`. If `advance` refuses, it prints each failed check with its `Fix:`; do those and run it again. Never move a ticket with `bump`.

## Brief
You are the researcher. Report **facts only** with `path:line` citations. Do not propose options or redesigns.

### Work
Start from the feature map: run `feature_map_sync`, read `$(feature_map_path)` (`references/feature-map.md`), and begin tracing at the feature or entry point the ticket touches. Search the repo only for what the map does not cover.

Answer concisely in `notes/02-researcher.md` (`## Work`):
1. **Real Call Paths (Reachability Map):** Trace how requests/jobs actually enter and flow through this area (e.g., `Route -> Middleware / Auth -> FormRequest validation -> Controller -> Job / Action -> DB`). Explicitly note what upstream guards (validation, auth, DB constraints, single-worker queues) already protect the path—this prevents downstream critics from inventing impossible edge cases.
2. **Code Structure & Brownfield Clues:** Where relevant modules live (`path:line`) and which legacy files nearby must not be imitated (e.g., existing God-services).
3. **Rules in Play:** Run `pin_rules <paths this ticket will touch>` (files or directories you found above). It writes the matching rules into `## Rules` of `spec.md`; cite their ids in your note, and mark which ones are `· checked` (enforced by `rules_check`). Do not read the whole rules directory.
4. **Existing Helpers / Tests:** Reusable helpers, existing test files, and test/lint commands from `config.json`.
5. **Constraints / Unknowns:** Only hard technical constraints or real unknowns blocking the plan.

Stop reading once the Architect has enough facts to design Code Shape and decisions.

### Clarify
Usually `nothing to ask`. Only ask if two specs/contracts directly contradict each other.

### Critique
At `medium`: `critique: none at medium` (Architect's pass covers both). At `high`: check only for uncited claims or missing call paths.

### Feedback
Write `## Feedback` in `02-researcher.md`, append *Constraints & Reachable Paths* to `## What` in `summary.md`, and log `feedback written`.
