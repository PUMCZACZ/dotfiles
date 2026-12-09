# Build Cycle (`step-by-step` & `autopilot`)

The Developer and QA share the build phase. How it executes depends on `buildMode` (from `.spec-flow/config.json` or the spec's frontmatter).

---

## Mode A: `step-by-step` (Default — Recommended for Brownfield)

Designed to prevent runaway low-quality code on legacy repositories and keep the owner in control of code shape.

For each **Step** defined in `## Code Shape` / `## Plan`:

1. **Goal Anchor check:** Re-read `## Goal Anchor` (1 line) and `## Rules` in `spec.md` (only the rules pinned for this ticket).
2. **Implement 1 small step:** Create/edit only the 1–2 cohesive classes/files belonging to this step + its proof test (seen red before passing, or verified via failing assertion).
3. **Run checks:** Run `commands.singleTest` and `commands.lint` (if configured in `config.json`).
4. **Owner Code Checkpoint (STOP & WAIT):** Present a compact checkpoint to the owner:
   - **Goal Anchor:** 1-line reminder of why we are building this.
   - **Step X/N complete:** clickable file links (`file://...`) with **1 sentence per class/file** stating its single responsibility.
   - **Checks:** exact command & pass/fail summary for test + lint.
   - **Next:** 1-line preview of Step X+1, asking: *"Kontynuować krok X+1, zmienić kształt kodu, czy przełączyć na `autopilot`?"*

Once all steps are approved, run full `commands.verify` (if set) and optional fresh reviewer check, then proceed to QA.

---

## Mode B: `autopilot`

When `buildMode` is `autopilot` (via config or owner instruction):

1. Implement all plan tasks in order, writing proof tests and keeping **1 responsibility per class** and the pinned `## Rules`.
2. **Review + Test Rounds (`snap`):**
   - Take snapshot `T=$(snap)`.
   - Start fresh `reviewer` (`resolve_model reviewer`) + run tests/lint (`commands.verify`, `commands.lint`).
   - **Round 1:** Full diff review against `## Goal Anchor`, `## Code Shape`, `## Plan`, `## Rules` plus `rules_for` on the changed files, and the Reachability Rule (`references/critic.md`).
   - **Round 2+:** Delta review (`git diff <prev_tree> <curr_tree>`) checking only fixes and callers.
   - If an item fails review/tests twice, escalate Developer tier with `resolve_model developer auto "$LEVEL" env` + `--retry` (`max` tier).
   - Cap: 3 rounds (2 at `light`) before asking the owner.
3. Log each round cleanly in `notes/04-developer.md` under `## Critique` via `section_line`.

---

## Git Commit & Push Rules

Never silently commit or push unless configured:
- Read `defaults.autoCommit` and `defaults.autoPush` from `.spec-flow/config.json`.
- If `autoCommit` is `false` (default): leave changes cleanly in the working tree for owner review, or ask before committing.
- If `autoCommit` is `true`: stage changed repo files **by path** (never `.spec-flow/`), with hooks enabled (fix failing hooks, never bypass).
- Only push if `autoPush` is `true` or the owner explicitly requests it; never force-push or push directly to a deploying branch without explicit owner approval.
