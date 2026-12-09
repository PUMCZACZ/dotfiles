{ pkgs, ... }:
let
  specFlow = import ../../packages/spec-flow { inherit pkgs; };
  obsidian = import ../../packages/spec-flow/obsidian.nix { inherit pkgs; };
  root = "${specFlow}/share/spec-flow";
  commands = [
    "spec"
    "spec-analyst"
    "spec-architect"
    "spec-board"
    "spec-close"
    "spec-critic"
    "spec-developer"
    "spec-new"
    "spec-postmortem"
    "spec-qa"
    "spec-researcher"
  ];
in
{
  home.packages = [
    specFlow
    obsidian
  ];
  home.file = {
    ".agents/skills/spec-flow".source = "${root}/skill";
    ".claude/skills/spec-flow".source = "${root}/skill";
    ".local/bin/obsidian".source = "${obsidian}/bin/obsidian";
    "Applications/Obsidian (Nix).app".source = "${obsidian}/Applications/Obsidian.app";
  }
  // builtins.listToAttrs (
    pkgs.lib.concatMap (name: [
      {
        name = ".agents/skills/${name}";
        value.source = "${root}/skills/${name}";
      }
      {
        name = ".claude/commands/${name}.md";
        value.source = "${root}/commands/${name}.md";
      }
    ]) commands
  );
}
