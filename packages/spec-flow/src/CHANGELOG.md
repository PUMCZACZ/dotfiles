# Changelog

Every release bumps `VERSION` and adds a section here; the build fails without it.
A workspace (`.spec-flow/config.json` `specFlowVersion`) is upgraded with `spec_upgrade`; the
migration for a version is listed under it.

Semver: **major** breaks a workspace for older skills with no migration path, **minor** adds
features or a workspace migration (an older skill refuses a workspace at a newer minor),
**patch** fixes behaviour without touching the workspace format.

## 2.3.0 — 2026-12-10

- Brief template: `brief/index.html`, `brief.css`, `brief.js` ship with the skill; `render_brief`
  fills them from `brief.json` and a repo can override any of them in `.spec-flow/brief/`. New
  layout: reading column, table of contents, code shape as a table, folded facts and assumptions,
  light/dark theme remembered, picks survive a reload.
- Mermaid diagrams: `flow.diagram` and `diagrams[]` in `brief.json`, drawn from a vendored
  `mermaid.min.js` (12.4.1, offline) with the CDN as fallback; a broken diagram shows its error and
  source instead of an empty box.
- Less text: `render_brief` lints every field against a length limit (`brief lint:` on stderr,
  `--strict` fails); the architect fixes warnings before showing the brief.
- Answers come back by themselves: `brief_wait` serves the brief on 127.0.0.1 (token), and
  **Wyślij do agenta** writes `answers.md`/`answers.json`, prints them and exits, which wakes the
  waiting session (Claude Code background task, Antigravity/Codex long-running command).
  `--push auto|rex|tmux` (or `defaults.briefPush`) also types a pointer into the agent's terminal
  pane. `brief_answers [--consume]` reads pending answers on resume. Copy/paste stays as fallback.
- `render_brief` no longer opens the browser; `brief_wait` does.

No workspace migration (`defaults.briefPush` is optional, default `none`).

## 2.2.0 — 2026-12-10

- Size means reasoning, not file count: `L` now routes to `balanced` (Sonnet), only `XL` to `strong`
  (Opus). `task_lint` no longer warns per size on file count, only past 15 files.
- Pins: `modelsOverride.pin.<role>` (tier, model name, or `{tier, model, effort}`) fixes a stage's
  model; `task_add --model/--effort` pins one task. Precedence retry > task > role pin > size > level,
  reported as `MODEL_SOURCE`.

No workspace migration.

## 2.1.0 — 2026-12-10

- Decision ledger (`.spec-flow/decisions.jsonl`): `decision_find` before asking, `decision_ask`
  for open questions in autopilot, cites/refutes, owner review queue (`references/decisions.md`).
- Tasks: one file per plan step under `tickets/<ID>/tasks/`, with size → model routing,
  `needs`/`waits`, `task_ready` (`references/tasks.md`).
- Test telemetry measured by `run_tests` from tree snapshots and JUnit reports: catch, rewritten,
  flaky, environment.
- Versioning: `VERSION`, this changelog, `specFlowVersion` in the workspace, `flowVersion` in
  each ticket, `spec_version_check` on every `resolve_spec`, `spec_upgrade`.

Migration (`spec_upgrade --apply`):
- `brownfield.rules` in `config.json` move to `.spec-flow/rules/` (as `rules_migrate`).
- `commands.singleTest` / `commands.verify` get the JUnit flag with `{junit}` for pytest,
  PHPUnit/Pest/`artisan test`, Vitest and gotestsum; other runners are listed as owner todos.

## 2.0.0

Baseline before versioning: Goal Anchor, HTML decision briefs, model routing by tier, scoped
rules with checks, feature map, step-by-step / autopilot. Workspaces without
`specFlowVersion` are treated as 2.0.0.
