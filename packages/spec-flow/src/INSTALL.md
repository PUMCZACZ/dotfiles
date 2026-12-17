# Installing Spec Flow

Spec Flow works across **Antigravity** (`~/.agents/skills/`) and **Claude Code** (`~/.claude/skills/` and `~/.claude/commands/`) using only standard macOS/Linux CLI tools (`bash`, `zsh`, `git`, `python3`). No Obsidian or external runtime is needed.

## 1. Prerequisites

Check required tools:

```bash
for t in bash zsh git python3 awk sed find grep mktemp; do
  command -v "$t" >/dev/null && echo "ok  $t" || echo "MISSING $t"
done
```

## 2. Installing via Nix dotfiles

From `~/Projects/dotfiles`:

```bash
./scripts/install-spec-flow.sh
```

This builds `#spec-flow` and links:
- `~/.agents/skills/spec-flow` and all 11 `~/.agents/skills/spec*` skills (Antigravity / Pi / Codex)
- `~/.claude/skills/spec-flow` and `~/.claude/commands/spec*.md` (Claude Code)

The package also builds the transition engine `specflow` from `packages/spec-flow/engine/` (Go): it ships as `skill/bin/specflow`, where `flow.sh` finds it, and on `PATH` through the profile. Without Nix: `cd packages/spec-flow/engine && go build -o ~/.local/bin/specflow .` (or point `SPECFLOW_BIN` at it).

## 3. Updating (every machine)

The installed version is in `~/.agents/skills/spec-flow/VERSION`; what changed is in `CHANGELOG.md` next to it.

```bash
cd ~/Projects/dotfiles && git pull && ./scripts/install-spec-flow.sh   # or a full home-manager switch
```

Then, in each repo that already has `.spec-flow/`:

```text
/spec-board upgrade        # shows the changelog and the dry run, applies on approval
```

or by hand: `spec_upgrade` (dry run), `spec_upgrade --apply`. A repo whose workspace was upgraded on a newer machine refuses an older skill (`resolve_spec` fails with the update command), so an outdated agent cannot half-use features it does not know.

**Releasing a change:** bump `packages/spec-flow/src/VERSION` (semver, see `CHANGELOG.md`), add its `## <version>` section to `CHANGELOG.md` (the Nix build fails without it), run `go test ./...` in `packages/spec-flow/engine` when the engine changed (the Nix build runs it too; a dependency change needs a new `vendorHash` in `default.nix`), and when the workspace format changes add a migration to `scripts/upgrade.py` `MIGRATIONS` with a test in `flow.test.sh`.

## 4. Global Model Routing Override (Optional)

Built-in model mappings live in `references/models.json`. To customize tiers or provider models globally without touching the package, create `~/.config/spec-flow/models.json` with partial overrides (deep-merged over defaults).

## 5. Per-Repository Setup

In any repository, run:

```text
/spec-board init
```

Or automatically on first `/spec "..."`. This creates `.spec-flow/config.json`, `.spec-flow/board.md`, and adds `.spec-flow/` to `.git/info/exclude` without touching tracked `.gitignore`.

## 6. Self-Test

```bash
bash ~/.agents/skills/spec-flow/scripts/flow.test.sh
zsh ~/.agents/skills/spec-flow/scripts/flow.test.sh
```
