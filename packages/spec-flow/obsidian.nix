{ pkgs }:
# The locked nixpkgs installer predates Spec Flow's required CLI version.
pkgs.obsidian.overrideAttrs (old: {
  version = "1.15.0";
  sourceRoot = "Obsidian 1.15.0-universal/Obsidian.app";
  nativeBuildInputs = (old.nativeBuildInputs or [ ]) ++ [ pkgs.makeWrapper ];
  postFixup = (old.postFixup or "") + ''
    wrapProgram "$out/bin/obsidian" --run '
      if ! /usr/bin/pgrep -f "^'"$out"'/Applications/Obsidian.app/Contents/MacOS/Obsidian$" >/dev/null; then
        echo "Obsidian CLI requires the running app. Start it in the background:" >&2
        echo "open -g \"$HOME/Applications/Obsidian (Nix).app\"" >&2
        exit 1
      fi
    '
  '';
  src = pkgs.fetchurl {
    url = "https://github.com/obsidianmd/obsidian-releases/releases/download/v1.15.0/Obsidian-1.15.0.dmg";
    hash = "sha256-0/g35v0++vZfoL7Jh7GClpgpldTdrjFxp/f2fg4reqg=";
  };
})
