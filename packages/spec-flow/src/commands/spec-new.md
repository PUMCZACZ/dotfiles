---
description: Open a new ticket under .spec-flow/tickets/<ID>-<slug>/ with Goal Anchor, local board card, and optional fix fast-path.
argument-hint: "[fix] [ID] <title> [light|medium|high] [pragmatic|standard|strict] [step-by-step|autopilot] [session|subagents]"
---

# /spec-new `[fix] [ID] <title> [light|medium|high] [pragmatic|standard|strict] [step-by-step|autopilot] [session|subagents]`

Scaffolds a new ticket in `<repo>/.spec-flow/tickets/<ID>-<slug>/` (initializing `.spec-flow/` and `.git/info/exclude` if missing).

## Steps

1. **Source `flow.sh` and ensure repo init:**
   ```bash
   FLOW=$(git rev-parse --show-toplevel 2>/dev/null)/.spec-flow/skill/scripts/flow.sh
   [ -f "$FLOW" ] || FLOW=~/.agents/skills/spec-flow/scripts/flow.sh
   [ -f "$FLOW" ] || FLOW=~/.claude/skills/spec-flow/scripts/flow.sh
   . "$FLOW"
   [ -f "$CONFIG" ] || init_repo
   ```
2. **Parse arguments:**
   - Leading `fix` sets `KIND=fix` (default `change`).
   - Extract any bare flags (`light|medium|high`, `pragmatic|standard|strict`, `step-by-step|autopilot`, `session|subagents`).
   - Check if remaining text starts with `<PREFIX>-<NUM>` (`^[A-Z]{2,5}-[0-9]+$`). If so, pass as explicit ID; otherwise let `open_ticket` allocate the next ID.
   - If `level` was not explicitly given: `fix` defaults to `light`; `change` defaults to `cfg_get defaults.level medium` (or `high` only if an irreversible tripwire like breaking public API, destructive migration, or auth/billing is present).
3. **Create the ticket:**
   - Call `open_ticket "$TITLE" "$REQ_ID" "$LEVEL" "$RIGOR" "$BUILD_MODE" "$MODE"` and `resolve_spec "$ID"`.
   - If the user set `level` explicitly, log `set_level "$LEVEL" "owner: $LEVEL"`; otherwise `set_level "$LEVEL" "spec: classified from brief"`.
4. **Route entry actor:**
   - `change` at `light`: enters at Architect (planner): `advance architect --note "light: entered as planner"`.
   - `change` at `medium`/`high`: enters at Analyst: `advance analyst`.
   - `fix`: writes a 1-task `## Plan` (`fix: <symptom>`) and 1 gate row directly into `spec.md`, updates `## Goal Anchor` with `  - [ ] AC1 — <the symptom no longer happens>`, and enters at Developer: `advance developer --note "fix"`.
5. **Confirm:** Print `<ID> — <TITLE>`, path to `$TDIR/spec.md`, active `level`/`rigor`/`buildMode`, and branch `$BRANCH`.
