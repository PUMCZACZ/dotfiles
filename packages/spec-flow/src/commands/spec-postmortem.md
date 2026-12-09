---
description: Run a short, fast-tier post-mortem at spec close to capture scoped rules (.spec-flow/rules/) or repo invariants for AGENTS.md.
argument-hint: "[ID]"
---

# /spec-postmortem `[ID]`

Runs on the `fast` tier (`resolve_model postmortem auto "$LEVEL" env`) to turn concrete run friction into at most 1–3 actionable rules.

## Steps
1. Source `flow.sh` and run `resolve_spec "$1"`.
2. Read `$SPEC`, `$TDIR/summary.md`, `$TDIR/notes/*.md`, `$CONFIG`, and `rules_list` (the index of existing rules, one line each).
3. Write `$TDIR/notes/postmortem.md` following `references/postmortem.md`:
   - What worked cleanly
   - Concrete friction (reopened decisions, code-shape fixes, brownfield pitfalls)
   - Proposed improvements (sharpen an existing rule, a new rule with the narrowest scope, a command fix in `config.json`, or 1 line in `AGENTS.md`/`CLAUDE.md`)
4. Present proposed improvements to the owner and apply **only** the approved ones (`rules_add` / edit the rule file, add `check:` and `fix:` when proposed, then `rules_lint` and `rules_check`).
