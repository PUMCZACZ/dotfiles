# Formats & Local Workspace Layout

## Repository Layout

All spec-flow working files live inside `<repo>/.spec-flow/`, excluded from Git via `.git/info/exclude`:

```text
<repo>/
├── .spec-flow/                       # git-excluded local workshop
│   ├── config.json                   # per-repo settings, commands, model overrides
│   ├── board.md                      # local Kanban summary across tickets in this repo
│   ├── feature-map.md                # what a user can do + generated entry points (references/feature-map.md)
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
  "idPrefix": "CP",
  "baseBranch": "main",
  "provider": "auto",
  "defaults": {
    "level": "medium",
    "rigor": "pragmatic",
    "buildMode": "step-by-step",
    "executionMode": "session",
    "autoOpenBrief": true,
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
    "singleTest": "php artisan test --filter=",
    "verify": "php artisan test",
    "lint": "./vendor/bin/pint --test"
  },
  "gatePlaces": [
    { "name": "local", "ownerStart": false, "description": "PHPUnit + Pint local run" }
  ],
  "modelsOverride": {}
}
```

`paths.rulesDir` is optional (default `.spec-flow/rules`); so are `paths.featureMap` (default `.spec-flow/feature-map.md`) and `featureMap.entrypoints` (preset ids to run; default all, see `references/feature-map.md`). Rules are files, not config: see `references/rules.md`. A legacy `brownfield.rules` array still loads as global rules until `rules_migrate` moves it.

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
created: 2026-12-07
updated: 2026-12-07
---
<!-- spec-card -->

# CP-12 — Retry failed webhooks

## Goal Anchor
- **Cel:** ...
- **Gotowe:** ...
- **Poza zakresem:** ...

## Rules
- `thin-controllers` (blocks · app/Http/**) Keep controllers thin: FormRequest -> Action -> Resource/Response.

## Summary

## Code Shape

## Plan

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
