# Feature Map

One file that says **what a user can do and where it lives in code**, so a researcher starts from a known entry point instead of searching the repo from scratch on every ticket.

- Default: `.spec-flow/feature-map.md` (git-excluded). Override with `paths.featureMap` in `config.json` (e.g. `"docs/feature-map.md"` to track it in Git).
- Two parts: **Features** (written by agents and people) and **Entry points** (generated, between markers).

## Features (hand-written, kept current)

One `###` section per user-facing feature:

```markdown
### Device settings (/devices/<id>)
- user sees: form with name and interval; save shows a flash message
- entry: src/hmc26/web/devices.py:device_settings -> src/hmc26/devices/service.py
- tests: tests/web/test_device_settings.py
```

- `user sees:` the feature from the user's side, in one line.
- `entry:` the real call path, `file:function -> file -> ...` (the same path the researcher traces for reachability).
- `tests:` where the proof tests live.
- Keep each section under ~5 lines. Details belong in code and tickets, not here.

## Entry Points (generated)

`feature_map_sync` scans the repo with ast-grep and rewrites only the block between `<!-- spec-flow:entrypoints:begin ... -->` and `<!-- spec-flow:entrypoints:end -->`: one table per entry-point rule, with entry (`GET /health`, `SettingsScreen`), handler and `file:line`. Never edit that block by hand.

Entry-point rules are ast-grep YAML files:

| Preset (`entrypoints/` in the skill) | Finds |
|---|---|
| `python-route` | Decorator routes: Litestar `@get("/x")`, FastAPI/Flask `@app.get("/x")`, `@router.route(...)` |
| `ts-route`, `js-route` | Method-call routes: Express, Hono, Fastify, Koa router (`router.get('/x', ...)`) |
| `swiftui-screen` | SwiftUI `View`s named `*Screen`, `*Root`, `*Page` |

- All presets run by default; a preset with no hits adds nothing. Limit them with `"featureMap": {"entrypoints": ["python-route"]}` in `config.json`.
- A repo adds its own rule in `.spec-flow/entrypoints/<id>.yml` (same `id` replaces a preset). Name captures with metavariables: `$METHOD` or `$DEC` (method or decorator), `$PATH` (route path), `$NAME` (handler or screen). Try it first with `ast-grep scan --rule <file> .`.
- ast-grep sees syntax, not imports or types: it finds where an entry point is declared, not the full call chain behind it. The `entry:` lines under Features carry the chain.

## Who Does What

| Actor | Action |
|---|---|
| Researcher | Runs `feature_map_sync` (cheap: it only rewrites the generated block), then reads the feature map first. Starts tracing from the matching feature or entry point; only searches the repo for what the map does not cover. |
| Architect | Names in Code Shape the feature section the ticket changes, or says it adds a new one. |
| Close | Runs `feature_map_sync`, then updates or adds the Features section for what the ticket shipped (new route or screen, moved handler, new tests), then `feature_map_check`. |
| `/spec-board map` | Sync + check on demand; proposes Features sections for entry points no feature names yet. |

## Commands (`flow.sh`)

| Function | Purpose |
|---|---|
| `feature_map_path` | Prints the feature map path. |
| `feature_map_sync` | Creates the file if missing (skeleton + Features), regenerates Entry points. |
| `feature_map_check` | Warns on `entry:`/`tests:` paths that no longer exist; lists entry-point files that no Features section names. |
