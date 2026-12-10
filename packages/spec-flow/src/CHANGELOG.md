# Changelog

Every release bumps `VERSION` and adds a section here; the build fails without it.
A workspace (`.spec-flow/config.json` `specFlowVersion`) is upgraded with `spec_upgrade`; the
migration for a version is listed under it.

Semver: **major** breaks a workspace for older skills with no migration path, **minor** adds
features or a workspace migration (an older skill refuses a workspace at a newer minor),
**patch** fixes behaviour without touching the workspace format.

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
