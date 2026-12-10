---
description: Close a spec — verify green gates, write/accept ADR in docs/ADR/ only when expensive-to-reverse decisions exist, mark local board Done, and optionally run post-mortem.
argument-hint: "[ID]"
---

# /spec-close `[ID]`

Closes the ticket cleanly. Working notes stay local in `.spec-flow/tickets/<ID>-<slug>/` (git-excluded); only accepted ADRs (if needed) and code/tests enter Git.

## Steps
1. Source `flow.sh` and run `resolve_spec "$1"`.
2. **Verify Gates:** Refuse close if any Gate row in `spec.md` is neither `✅` nor explicitly accepted/skipped by the owner (`⏭` / `accepted risk: ...`), or if `rules_check` fails on a `blocks` rule.
3. **ADR (Only if needed):**
   - At `light`, or when no expensive-to-reverse decision was made, skip ADR.
   - Otherwise, write or update `$ADR_DIR/<ID>-<slug>.md` (status: `accepted`, Context from Goal Anchor/Constraints, Decision & Alternatives from `summary.md` `## Decisions`).
4. **Feature Map:** Run `feature_map_sync`. If the ticket added, moved or removed a user-facing feature, update or add its section under `## Features` in `$(feature_map_path)` (`user sees` / `entry` / `tests`, see `references/feature-map.md`). Run `feature_map_check` and fix stale paths this ticket caused.
5. **Finalize `spec.md` & Board:**
   - Update `spec.md` with a short `## Shipped` summary (files touched, verification command results, ADR link if any).
   - Run `bump done done "closed"` (updates `spec.md` and moves card to `Done` in `.spec-flow/board.md`).
6. **Owner queue:** Run `decision_review --limit 5`. If it lists open questions this ticket raised, or refuted or relied-on decisions from this ticket, show them in the close message (one line each) so the owner can answer, confirm or supersede them.
7. **Post-mortem:**
   - If `level` is `medium`/`high` OR friction occurred (`light` when red/overridden), run `/spec-postmortem $ID` (using `fast` tier).
8. **Git reminder:** Respect `defaults.autoCommit` / `defaults.autoPush` in `.spec-flow/config.json`. Confirm `git status --short` shows zero `.spec-flow/` files tracked.
