# Tasks (One File per Step)

A ticket's plan is a set of **tasks**: each step of `## Code Shape` becomes its own file under the ticket, small enough that a fresh agent finishes it from that file alone.

```text
.spec-flow/tickets/<ID>-<slug>/tasks/
├── T1-dispatch-webhook-job.md
└── T2-retry-policy.md
```

`spec.md` stays the overview: `task_plan` mirrors every task into `## Plan` between `<!-- tasks -->` markers (the Gate table and anything else in `## Plan` are kept).

## What a Task Holds

| Field | Meaning |
|---|---|
| `title` + `## Goal` | One goal, one sentence. Plus the ticket's Goal Anchor line, copied in. |
| `size` | How much **reasoning** the task needs, not how many files it touches (see below). Picks the developer model. |
| `model` / `effort` | Optional pin for this one task: a tier (`fast`, `balanced`, `strong`, `max`) or a model name, plus effort. Beats role pins and size. |
| `files` | Every file the task creates or changes. `## Rules` holds only the rules whose scope matches them. |
| `decisions` | Ledger ids the task relies on; `## Decisions` copies their text so the agent never searches the ledger. |
| `needs` | Tasks that must be `done` first. |
| `waits` | Open ledger questions (`decision_ask`) the task cannot start without. |
| `proof` | The test that proves the goal (seen red first). |
| `status` | `todo` → `doing` → `done` (`blocked` when it hits something only the owner can settle). |

Good task: one goal, one proof test, no "and". File count is not size: a feature following existing patterns across 8 files is still `M`. `task_lint` only suggests a split past 15 files, for reviewability. When a task needs the whole `spec.md` to make sense, it is too big or the goal is vague: split it or sharpen the goal.

## Size → Model

Size is the reasoning a task needs:

| Size | Means | Default tier (Claude Code) |
|---|---|---|
| `S` | Mechanical: rename, wiring, a copy of an existing pattern | `fast` (Haiku) |
| `M` | A feature built from patterns the repo already has, any number of files | `balanced` (Sonnet) |
| `L` | Something new for this repo: a new pattern, tricky logic, cross-module behaviour | `balanced` (Sonnet) |
| `XL` | Concurrency, data migration, money/auth, or a design the repo has never had; split it if it can be split | `strong` (Opus) |

Opus is not the default for big tasks: it comes in for `XL`, at `level: high` floors, or on the second failed round (`max`, always, whatever is pinned).

### Pinning

Precedence: **retry > task pin > role pin > size > level**. `resolve_model` reports which one decided (`MODEL_SOURCE`: `retry`, `task`, `pin`, `size`, `level`).

- **Role pin** (always this model for a stage), in `.spec-flow/config.json` for one repo or `~/.config/spec-flow/models.json` for all:
  ```json
  "modelsOverride": {
    "pin": {
      "developer": "balanced",
      "architect": { "model": "opus", "effort": "medium" },
      "reviewer": "strong"
    }
  }
  ```
  A pin is a tier name, a model name, or `{ "tier"?, "model"?, "effort"? }`.
- **Task pin:** `task_add ... --model strong --effort xhigh` (or edit `model:` / `effort:` in the task file). Use it for the one task that is harder than its size says.
- **Size table:** `"modelsOverride": { "sizes": { "L": "strong" } }` to change the defaults themselves.

## Lifecycle

1. **Architect** creates tasks instead of prose steps: `task_add "<title>" <size> [--needs T1] [--decision D-3] [--waits D-4] --proof <test> -- <files...>`, then `task_lint` (unknown needs, cycles, cites missing or superseded in the ledger, more than 15 files, no proof).
2. **Developer** picks from `task_ready` (needs done, waits answered), runs `task_set T<n> doing`, reads only the task file, builds it, and closes with `task_set T<n> done "<one line>"`. Each task is one `step-by-step` checkpoint.
3. **Subagents / autopilot:** every task `task_ready` prints can run in parallel, each on `task_model T<n>`, handed only the task file path and `spec.md` (for the Gate table). Tasks touching the same file are not run together: give one `needs` on the other.
4. **QA / close** read `## Plan`: all tasks `done` before the gate.

Tasks live in `.spec-flow/` with the rest of the ticket: git-excluded, local.
