{ pkgs, ... }:
let
  agentPackages = import ../../packages/agents { inherit pkgs; };
in
{
  home.packages = [
    pkgs.git
    pkgs.gh
    pkgs.ast-grep
    agentPackages.codex
    agentPackages.pi
    agentPackages.agent-browser
    agentPackages.observationalMemory
    agentPackages.acpx
  ];

  home.file = {
    ".pi/agent/AGENTS.md".source = ../../home/pi/AGENTS.md;
    ".pi/agent/extensions/code-search.ts".source = ../../home/pi/extensions/code-search.ts;
    ".pi/agent/extensions/ask-user.ts".source = ../../home/pi/extensions/ask-user.ts;
    ".pi/agent/extensions/web-search.ts".source = ../../home/pi/extensions/web-search.ts;
  };
}
