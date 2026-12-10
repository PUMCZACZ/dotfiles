#!/bin/bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd -P)"
export PATH="/nix/var/nix/profiles/default/bin:/usr/bin:/bin:/usr/sbin:/sbin"
release="$(curl -fsSL https://api.github.com/repos/tontinton/maki/releases/latest)"
MAKI_VERSION="$(printf '%s' "$release" | jq -er '.tag_name | select(test("^v[0-9]+\\.[0-9]+\\.[0-9]+$"))')"
MAKI_URL="$(printf '%s' "$release" | jq -er --arg v "$MAKI_VERSION" '.assets[] | select(.name == ("maki-" + $v + "-aarch64-apple-darwin.tar.gz")) | .browser_download_url')"
MAKI_HASH="$(printf '%s' "$release" | jq -er --arg v "$MAKI_VERSION" '.assets[] | select(.name == ("maki-" + $v + "-aarch64-apple-darwin.tar.gz")) | .digest | select(test("^sha256:[0-9a-f]{64}$")) | sub("^sha256:"; "")')"
export MAKI_VERSION MAKI_URL MAKI_HASH
export MAKI_DOTFILES="$repo_dir"
mkdir -p "$HOME/.local/state/nix/profiles"
# shellcheck disable=SC2016 # The Nix expression reads MAKI_* with builtins.getEnv.
nix build --no-link --impure --profile "$HOME/.local/state/nix/profiles/maki" --expr '
  let
    flake = builtins.getFlake ("path:" + builtins.getEnv "MAKI_DOTFILES");
    pkgs = import flake.inputs.nixpkgs { system = "aarch64-darwin"; };
  in pkgs.stdenvNoCC.mkDerivation {
    pname = "maki";
    version = builtins.getEnv "MAKI_VERSION";
    src = pkgs.fetchurl { url = builtins.getEnv "MAKI_URL"; sha256 = builtins.getEnv "MAKI_HASH"; };
    sourceRoot = ".";
    installPhase = "mkdir -p $out/bin; install -m 755 maki $out/bin/maki";
  }'
"$HOME/.local/state/nix/profiles/maki/bin/maki" --version
