# Formats & Local Workspace Layout

## Repository Layout

All spec-flow working files live inside `<repo>/.spec-flow/`, excluded from Git via `.git/info/exclude`:

```text
<repo>/
├── .spec-flow/                       # git-excluded local workshop
│   ├── config.json                   # per-repo settings, commands, model overrides
│   ├── board.md                      # local Kanban summary across tickets in this repo
│   ├── feature-map.md                # what a user can do + generated entry points (references/feature-map.md)
│   ├── decisions.jsonl               # decision ledger: D-n choices, open questions, cites (references/decisions.md)
│   ├── workflow.yaml                 # optional: this repo's own transition contract (references/workflow.md)
│   ├── telemetry/                    # test-catches.jsonl + test-state.json + runs.jsonl from run_tests
│   ├── brief/                        # optional repo overrides of index.html / brief.css / brief.js
│   ├── entrypoints/<id>.yml          # optional repo ast-grep entry-point rules
│   ├── rules/
│   │   ├── <id>.md                   # one scoped rule per file (references/rules.md)
│   │   └── <id>.yml                  # ast-grep pattern when the rule has `check: ast-grep`
│   └── tickets/
│       └── <ID>-<slug>/
│           ├── spec.md               # Goal Anchor, Rules, Code Shape, Plan, Gate table, Log
│           ├── summary.md            # Owner-facing current status & decisions
│           ├── brief.json            # Structured data for visual brief
│           ├── brief.html            # Rendered self-contained interactive HTML brief
│           ├── answers.md / .json    # owner's answers sent from brief.html (brief_wait); answers.applied.md once recorded
│           ├── transitions.jsonl     # every move the engine made (advance, block, adopt)
│           ├── approvals.jsonl       # owner approvals with their words (approve)
│           ├── proofs.jsonl          # acceptance criterion → test links (prove)
│           ├── tasks/
│           │   └── T<n>-<slug>.md    # one step = one task file (references/tasks.md)
│           └── notes/
│               ├── 01-analyst.md
│               ├── 02-researcher.md
│               ├── 03-architect.md
│               ├── 04-developer.md
│               ├── 05-qa.md
│               └── postmortem.md
└── docs/
    └── ADR/                          # tracked in Git ONLY when an expensive-to-reverse decision exists
        └── <ID>-<slug>.md
```

## `.spec-flow/config.json` Schema

```json
{
  "specFlowVersion": "2.1.0",
  "idPrefix": "CP",
  "baseBranch": "main",
  "provider": "auto",
  "defaults": {
    "level": "medium",
    "rigor": "pragmatic",
    "buildMode": "step-by-step",
    "executionMode": "session",
    "autoOpenBrief": true,
    "briefPush": "none",
    "autoCommit": false,
    "autoPush": false
  },
  "paths": {
    "adrDir": "docs/ADR",
    "rulesDir": ".spec-flow/rules",
    "guardrails": ["AGENTS.md", "CLAUDE.md"]
  },
  "brownfield": {
    "enabled": true
  },
  "commands": {
    "singleTest": "php artisan test --log-junit {junit} --filter=",
    "verify": "php artisan test --log-junit {junit}",
    "lint": "./vendor/bin/pint --test"
  },
  "gatePlaces": [
    { "name": "local", "ownerStart": false, "description": "PHPUnit + Pint local run" }
  ],
  "modelsOverride": {}
}
```

`paths.rulesDir` is optional (default `.spec-flow/rules`); so are `paths.decisions` (default `.spec-flow/decisions.jsonl`), `paths.telemetry` (default `.spec-flow/telemetry`), `commands.junitReport` (only for runners that cannot take `{junit}`, see `references/decisions.md`), `paths.featureMap` (default `.spec-flow/feature-map.md`) and `featureMap.entrypoints` (preset ids to run; default all, see `references/feature-map.md`). `defaults.briefPush` (`none` | `auto` | `rex` | `tmux`, default `none`) makes `brief_wait` also type a pointer to the answers into the agent's terminal pane (`references/decision-briefs.md`). Rules are files, not config: see `references/rules.md`. A legacy `brownfield.rules` array still loads as global rules until `rules_migrate` moves it.

## `spec.md` Frontmatter & Sections

```markdown
---
id: CP-12
title: Retry failed webhooks
step: architect
status: doing
mode: session
level: medium
rigor: pragmatic
buildMode: step-by-step
branch: feat/webhook-retry
repo: CallPage
flowVersion: 2.1.0
created: 2026-12-07
updated: 2026-12-07
---
<!-- spec-card -->

# CP-12 — Retry failed webhooks

## Goal Anchor
- **Cel:** ...
- **Gotowe:**
  - [ ] AC1 — <observable behaviour>
  - [ ] AC2 — ...
- **Poza zakresem:** ...

## Rules
- `thin-controllers` (blocks · app/Http/**) Keep controllers thin: FormRequest -> Action -> Resource/Response.

## Summary

## Code Shape

## Plan
<!-- tasks -->
- [x] T1 — DispatchWebhookJob + proof test (S · #D-1)
- [ ] T2 — RetryPolicy value object (M · #D-3 · needs T1 · waits #D-4)
<!-- /tasks -->

## Log
```

## Actor Note Format

```markdown
---
ticket: CP-12
actor: architect
critic: hard
---

# Architect — how

## Work

## Clarify

## Critique

## Feedback

## Log
- 2026-12-07 10:00 — opened
```
