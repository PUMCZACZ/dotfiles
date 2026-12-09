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

## 3. Global Model Routing Override (Optional)

Built-in model mappings live in `references/models.json`. To customize tiers or provider models globally without touching the package, create `~/.config/spec-flow/models.json` with partial overrides (deep-merged over defaults).

## 4. Per-Repository Setup

In any repository, run:

```text
/spec-board init
```

Or automatically on first `/spec "..."`. This creates `.spec-flow/config.json`, `.spec-flow/board.md`, and adds `.spec-flow/` to `.git/info/exclude` without touching tracked `.gitignore`.

## 5. Self-Test

```bash
bash ~/.agents/skills/spec-flow/scripts/flow.test.sh
zsh ~/.agents/skills/spec-flow/scripts/flow.test.sh
```
