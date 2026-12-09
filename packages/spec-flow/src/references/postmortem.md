# Post-Mortem

Runs at `/spec-close` (optional/short at `light`, fresh `fast` agent at `medium`/`high` if friction occurred).

## Goal
Capture **only** actionable lessons that will save time or improve code quality on the next ticket in this repository.

## Output Target (`notes/postmortem.md`)

```markdown
## YYYY-MM-DD — <ID>, <outcome>

### Worked
- <what went smoothly>

### Friction / Fixes
- <what caused retries, unclear questions, or brownfield code issues>

### Proposed Improvements
- [ ] P1 — rule `<id>` (new or sharpened), scope `<narrowest glob>`, severity `blocks|should`: "<1–2 sentence statement>"; check: `<grep/test command>` | `ast-grep` (+ `<id>.yml` pattern) | none: <why it cannot be checked>; fix: "<one line>"
- [ ] P2 — `AGENTS.md` / `CLAUDE.md`: "<repo-specific command or invariant>"
```

## Rules, Not a Growing List
- **Correction → check.** Every correction first asks: can a grep, an ast-grep pattern or a test catch this mistake next time? If yes, the proposal carries that `check:` and a `fix:` line that points at the root cause (`references/rules.md`). Prose-only rules are the fallback, and the proposal says why no check fits.
- Run `rules_list` first. If an existing rule covers the friction, propose sharpening its statement or scope instead of a new rule.
- A new rule gets the **narrowest scope** that covers the files where the mistake happened (`references/rules.md`). Propose `*` only for a convention that holds everywhere, and only while `rules_lint` stays within the global budget.
- A convention every agent in the repo should follow (not only spec-flow) goes to `AGENTS.md` / `CLAUDE.md` instead.

## Execution Rule
Propose improvements to the owner first. Apply **only** what the owner approves: new rules via `rules_add <id> <scope> <severity> $ID < body`, edits directly in `<rulesDir>/<id>.md` (update `source:` to this ticket; add `check:`/`fix:` and `<id>.yml` for ast-grep), then run `rules_lint` and `rules_check` on the files where the mistake happened: a new check must fail on the old mistake and pass on the fixed code. Command fixes go to `.spec-flow/config.json`; repo invariants to `AGENTS.md`/`CLAUDE.md`.
