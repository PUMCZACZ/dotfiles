# Firstmate + Pi + Herdr

Firstmate and its toolchain are available as opt-in flake packages. The ordinary
`pi` command keeps its Home Manager configuration.

## Managed inventory

All executable sources are immutable after the build. Versions change only by
editing `packages/agents/` and validating the resulting diff.

| Component | Version/revision | Owner and official source | Integrity lock | License |
|---|---|---|---|---|
| Spec Kit (`specify`, opt-in flake package) | 0.12.14 | Nix; nixpkgs `spec-kit` with pinned `github/spec-kit` source and Python dependencies | `sha256-BtkI…Fu4=` | MIT |
| agent-browser | 0.27.0 | Nix; nixpkgs `agent-browser` | `flake.lock` | Apache-2.0 |
| Codex | 0.167.0 | Nix; `openai/codex` release | `sha256-SyKi…X+k=` | Apache-2.0 |
| Pi | 1.5.2 | Nix; `earendil-works/pi` release | `sha256-VrXh…b3Zs=` | MIT |
| Firstmate | `7da4c3621370534ff9689843d2b77f34158057fb` | Nix; `kunchenguid/firstmate` | `sha256-aLQI…ipY=` | MIT |
| Herdr | 0.9.5 | Nix; `herdrdev/herdr` release | `sha256-+3fC…p+I=` | Apache-2.0 |
| Treehouse | 3.1.6 | Nix; `kunchenguid/treehouse` release | `sha256-CUri…JY8=` | MIT |
| no-mistakes | 1.84.0 | Nix; `kunchenguid/no-mistakes` release | `sha256-Ll+D…TZA=` | MIT |
| gh-axi | 0.1.44 | Nix; `kunchenguid/gh-axi` | source `sha256-uRGz…6UE=`, pnpm `sha256-2vlp…2d0=` | MIT |
| chrome-devtools-axi | 0.1.45 | Nix; `kunchenguid/chrome-devtools-axi` | source `sha256-Hn1K…Dzs=`, pnpm `sha256-MhpA…YaU=` | MIT |
| lavish-axi | 0.1.93 | Nix; `kunchenguid/lavish-axi` | source `sha256-GH3J…59A=`, pnpm `sha256-kZ//…J2Q=` | MIT |
| tasks-axi | 0.2.6 | Nix; `kunchenguid/tasks-axi` | source `sha256-nf6K…Zo=`, pnpm `sha256-BtnZ…cLg=` | MIT |
| quota-axi | 0.1.68 | Nix; `kunchenguid/quota-axi` | source `sha256-y0/q…9Ho=`, pnpm `sha256-4iAS…dOI=` | MIT |
| acpx | 0.21.1 | Nix; npm `acpx` and pinned dependencies | npm `sha256-y5S8…HkX8=` | MIT |
| Backpass | 0.1.40 | Nix; npm `backpass` | `sha512-VQdE…IzA==` | MIT |
| chrome-devtools-mcp | 1.7.0 | Nix; `ChromeDevTools/chrome-devtools-mcp`, including its pinned submodule | source `sha256-c23z…NIY=`, npm `sha256-yZdy…23c=` | Apache-2.0 |
| `gh`, Git, jq, Python, Node 24 | nixpkgs 26.05 closure | Nix/Home Manager | `flake.lock` | upstream licenses |

Full, non-abbreviated hashes live in `packages/agents/default.nix`. The table is
an audit index, not a second lock file.

## Ownership and private state

| State | Owner | Location | Nix rollback |
|---|---|---|---|
| Package declarations and launcher | this repository | `packages/agents/`, `modules/home/agents.nix` | restored |
| Firstmate code and Pi extensions | Nix | immutable store paths | restored |
| Firstmate data, config, projects and reports | Firstmate/user | `${XDG_DATA_HOME:-$HOME/.local/share}/firstmate` | preserved |
| Pi auth, sessions and trust | Pi/user | `~/.pi/agent` except HM-managed context/extensions below | preserved |
| Herdr config, socket, sessions and logs | Herdr/user | `~/.config/herdr` | preserved |
| GitHub auth and Keychain entries | `gh`/user | local config and Keychain | preserved |
| Chrome profiles and process state | Chrome/user | application-owned paths | preserved |
| agent-browser Chrome for Testing | agent-browser/user | user cache | preserved |

Home Manager owns `~/.pi/agent/AGENTS.md` and the `web-search.ts` extension.
The former Herdr interactive subagents and observational-memory extensions are
no longer installed; Pi's built-in compaction remains available. The rest of
`~/.pi` remains user-owned.
The profile does not copy Firstmate or its state into an application project.
The managed browser workflow instructions apply to regular `pi`. `firstmate-pi`
also exposes the `agent-browser` CLI in its process `PATH`, but does not explicitly disable Pi context files; loaded context depends on Pi trust and configuration. The CLI prints its
version-matched instructions with `agent-browser skills get core`.

## Spec Kit ownership

Build and inspect the standalone Spec Kit package:

```sh
out=$(nix build --no-link --print-out-paths path:.#spec-kit)
"$out/bin/specify" version
"$out/bin/specify" --help
```

## Launch

```sh
out=$(nix build --no-link --print-out-paths path:.#firstmate-pi)
PI_OFFLINE=1 "$out/bin/firstmate-pi" --list-models
"$out/bin/firstmate-pi"
```

`firstmate-pi`:

1. resolves a writable `FM_HOME` outside `/nix/store`;
2. sets `FM_ROOT_OVERRIDE` to the pinned snapshot;
3. fixes `FM_BACKEND=herdr` and `FM_PI_HARNESS=pi`;
4. supplies Git, `gh`, jq, Python, Node 24, `agent-browser` and other agent CLIs only in its process
   closure, leaving the normal NVM shell unchanged;
5. points `CHROME_DEVTOOLS_AXI_MCP_PATH` at the built 1.7.0 JavaScript entry;
6. changes directory to the immutable Firstmate root;
7. disables Pi extension discovery and explicitly loads only:
   `fm-calm.ts`, `fm-primary-turnend-guard.ts`, and
   `fm-primary-pi-watch.ts`.

The launcher forwards Pi arguments but never adds `--approve`. It fails before
Pi starts if its root, extension allowlist, closure tools, backend, or private
home is unsafe. Starting it does not register a project or perform Git writes.

## Trust and execution surface

Firstmate and Pi run with the full permissions of the user; a Treehouse
worktree is isolation from accidental checkout changes, not a security sandbox.
The three TypeScript extensions execute in the Pi process. Firstmate shell
scripts can spawn Herdr workspaces and call all listed CLIs. `gh-axi` and
no-mistakes can affect remote repositories when explicitly instructed.
`chrome-devtools-axi` can control an attached browser through the pinned MCP.

No AXI `setup hooks` command is run. This profile does not install SessionStart
hooks in Claude, Codex, OpenCode, Pi, or the shell. It also does not run
`fm-bootstrap.sh install`, `/updatefirstmate`, `npm install -g`, `npx -y`, or
any `*-axi update` command.

## Initial operating limit

The first real-project pilot is one read-only scout with `yolo=false`. Do not
start parallel Firstmate tasks. The new revision and durable-worktree isolation have not yet been validated
for parallel use; keep this limit until the fix is reviewed and isolation is
retested.

Google Chrome is an external, user-owned application in this slice. Its
presence and signature are audited, but Nix does not install, update, or roll it
back. Relay, remote secondmates, tmux, alternative backends, Linux, and multiple
hosts are out of scope.
