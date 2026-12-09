#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
profiles="$HOME/.local/state/nix/profiles"
mkdir -p "$profiles"

flow=$(nix build --no-link --print-out-paths --profile "$profiles/spec-flow" \
  --no-update-lock-file --no-write-lock-file "path:$repo_dir#spec-flow")

sources=("$flow/share/spec-flow/skill" "$flow/share/spec-flow/skill")
targets=("$HOME/.agents/skills/spec-flow" "$HOME/.claude/skills/spec-flow")
for command in "$flow"/share/spec-flow/commands/*.md; do
  name=$(basename "$command" .md)
  sources+=("$command" "$flow/share/spec-flow/skills/$name")
  targets+=("$HOME/.claude/commands/$name.md" "$HOME/.agents/skills/$name")
done

# Check every target before linking, including existing user-owned symlinks.
for target in "${targets[@]}"; do
  if [ -e "$target" ] || [ -L "$target" ]; then
    previous=$(readlink "$target" || true)
    case "$previous" in
      /nix/store/*-spec-flow-*/share/spec-flow/*|/nix/store/*-home-manager-files/*) ;;
      *) printf 'Refusing to replace an unmanaged file: %s -> %s\n' "$target" "$previous" >&2; exit 1 ;;
    esac
  fi
done

for ((i=0; i<${#targets[@]}; i++)); do
  mkdir -p "$(dirname "${targets[$i]}")"
  ln -sfn "${sources[$i]}" "${targets[$i]}"
  [ -e "${targets[$i]}" ] && [ "$(readlink "${targets[$i]}")" = "${sources[$i]}" ] || {
    printf 'Failed to verify installed link: %s\n' "${targets[$i]}" >&2
    exit 1
  }
done

printf 'Spec Flow installed from %s\n' "$flow"
