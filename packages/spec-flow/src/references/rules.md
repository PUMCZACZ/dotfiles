# Rules (Scoped, One File per Rule)

Repo rules (brownfield guards, code-shape conventions, "never imitate X") live as **one Markdown file per rule** in the rules directory, not in `config.json`. Each rule names the paths it applies to, and a ticket loads **only the rules that match the files it touches**. Context cost grows with the ticket's footprint, not with the size of the rulebook.

## Where Rules Live

- Default: `.spec-flow/rules/<id>.md` (git-excluded with the rest of `.spec-flow/`).
- Override with `paths.rulesDir` in `.spec-flow/config.json` (relative to the repo root), e.g. `"docs/agent-rules"` to track rules in Git and share them with the team and other agents.

## Rule File

```markdown
---
id: ios-mvvm
scope: ios/**
severity: blocks
source: UNB-12
added: 2026-12-09
check: ast-grep
fix: Move the logic into XScreen+ViewModel.swift; the view only binds state.
---

iOS screens are MVVM: XScreen.swift (view), XScreen+ViewModel.swift (@MainActor @Observable) and view-model tests; no logic in views.

## Why
Views stay dumb so view models are testable without UI.

## Example
- Good: `ios/Packages/Unbrainrot/Sources/Home/HomeScreen+ViewModel.swift`
- Bad: business logic inside `HomeScreen.swift` `body`
```

| Field | Meaning |
|---|---|
| `id` | Kebab-case, equal to the file name. |
| `scope` | Comma-separated globs over repo paths (`ios/**`, `src/web/**, src/hmc26/web/**`, `*.swift`). `*` crosses directories; a trailing `/` means the whole directory. `*` alone = global rule. |
| `severity` | `blocks` (violation is a `blocks` finding) or `should` (a `should` finding). |
| `source` | Ticket that introduced or last sharpened the rule (`migrated from config.json` for migrated rules). |
| `added` | Date the rule was written. |
| `check` | Optional. Makes the rule deterministic (see below). |
| `fix` | Optional. One line printed when the check fails: how to fix the root cause, not just the symptom. |

The **first paragraph** of the body is the rule statement: one or two sentences, the only text agents load by default. `## Why` and `## Example` are read on demand, when a statement is ambiguous or a finding is disputed.

## Checks: Corrections Become Code

A rule that only lives as prose is remembered by some agents, some of the time. When a mistake can be detected mechanically, give the rule a `check:` so every actor gets the same answer, with the exact location and the fix.

- **Shell check:** `check: <command>`, run from the repo root with bash. Exit 0 = pass; on failure its output is shown. `{files}` expands to the changed files inside the rule's scope (quoted). Use `grep -H` so single-file runs still print the path:
  ```yaml
  check: ! grep -HnE 'f"<|f'"'"'<' {files}
  ```
  Any command works: a test file, a lint with one rule enabled, a script in the repo.
- **ast-grep check:** `check: ast-grep` scans the files in scope with the ast-grep rule `<id>.yml` next to `<id>.md`. Every match is a violation. Prefer it to grep whenever the mistake is about code structure (inside a handler, a call on a type, a missing wrapper): it ignores comments and strings and sees multi-line code.
  ```yaml
  # .spec-flow/rules/thin-web-handlers.yml
  id: thin-web-handlers
  language: python
  rule:
    pattern: $DB.execute($$$)
    inside:
      kind: decorated_definition
      has: { pattern: "@$APP.route($$$)" }
      stopBy: end
  message: Handler queries the database
  note: Move the query into a service in src/hmc26/ and call it from the handler.
  ```
  `note:` is printed as the fix when the rule file has no `fix:`. Try a pattern with `ast-grep run -p '<pattern>' -l <lang> <path>` before saving it. The packaged spec-flow pins its own ast-grep; elsewhere set `SPEC_FLOW_AST_GREP` or install `ast-grep`.
- `rules_check [paths...]` runs every checked rule whose scope holds one of the paths (no paths = changed files vs `baseBranch`, uncommitted and untracked). It prints `✓`/`✗` per rule, the violations and the fix, and exits 1 when a `blocks` rule fails. A failed `should` rule is reported, never blocking.
- Digest lines of checked rules end in `· checked`: those rules are enforced by `rules_check`, the rest by reading.

## Who Loads What

| Actor | Action |
|---|---|
| Researcher | Runs `pin_rules <paths the ticket will touch>` → digest goes to `## Rules` in `spec.md`. |
| Architect | Re-runs `pin_rules <every path in Code Shape>` after designing Code Shape (replaces the digest), and designs against it. |
| Developer | Reads `## Rules` in `spec.md`. Never loads the whole rulebook. Runs `rules_check` before marking a step done and fixes every `blocks` failure. |
| Critic / Reviewer | Reads `## Rules`; Round 1 also runs `rules_for` with no arguments (files actually changed vs `baseBranch`) to catch rules for files outside the plan, and `rules_check`: each failure is a finding with the rule id. |
| QA | Runs `rules_check` as a gate row: a `blocks` failure makes the gate red. |
| Post-mortem | Runs `rules_list` before proposing a rule; prefers sharpening an existing rule over adding one, and a check over prose. |

Digest line format (what lands in `## Rules`):

```text
- `ios-mvvm` (blocks · ios/** · checked) iOS screens are MVVM: ... no logic in views.
```

The full rule is `<rulesDir>/<id>.md`.

## Keeping the Rulebook Small

- **Scope first.** A new rule gets the narrowest scope that still covers the recurring mistake. Global (`*`) rules are for conventions that truly hold everywhere.
- **Global budget: 8.** `rules_lint` warns past it. Repo-wide conventions that every agent (not only spec-flow) should follow belong in `AGENTS.md` / `CLAUDE.md`, not in global rules.
- **Check before prose.** If a grep, an ast-grep pattern or a test can catch the mistake, the rule gets a `check:`. `rules_check` reports how many rules still have none.
- **Edit before adding.** `rules_add` warns when a new statement is close to an existing rule; merge instead of stacking near-duplicates.
- **Retire stale rules.** `rules_lint` flags scopes that match no file in the repo, tracked or untracked (the code moved or was deleted): fix the scope or delete the file.
- Core spec-flow principles (one responsibility per class, no God-services) are in `SKILL.md` and need no rule file.

## Commands (`flow.sh`)

| Function | Purpose |
|---|---|
| `rules_dir` | Prints the rules directory (`paths.rulesDir` or `.spec-flow/rules`). |
| `rules_list` | One digest line per rule, global first. |
| `rules_for [paths...]` | Digest of rules matching the paths; no paths = files changed vs `baseBranch` + uncommitted + untracked. A directory path also matches rules scoped below it. |
| `pin_rules [paths...]` | Writes `rules_for` output into `## Rules` of the active `spec.md` (adds the section to older specs). |
| `rules_add <id> [scope] [blocks\|should] [source] < body` | Creates `<rulesDir>/<id>.md`; refuses an existing id; source defaults to the active ticket `$ID`. |
| `rules_check [paths...]` | Runs `check:` of every rule in scope; prints violations and `fix:`; exit 1 on a failed `blocks` rule. |
| `rules_lint` | Errors on missing statement, bad severity, or `check: ast-grep` without its `.yml`; warns on stale scopes, near-duplicates, global budget, unmigrated legacy rules. |
| `rules_migrate` | Moves `brownfield.rules` strings from `config.json` into rule files with `scope: *`; then narrow each scope by hand. |

## Legacy `brownfield.rules`

Until `rules_migrate` runs, strings in `config.json` `brownfield.rules` are still loaded as global rules (`legacy-N`) by every command above, so old repos keep working. `rules_for` prints a reminder on stderr while any remain. `brownfield.enabled` stays in `config.json`.
