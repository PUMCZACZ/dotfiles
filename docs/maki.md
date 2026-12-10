# Maki

Maki is installed from the latest non-prerelease GitHub release into the
dedicated Nix profile `~/.local/state/nix/profiles/maki`. The release archive
is checked against the SHA-256 digest published by GitHub. The user launchd job
`local.dotfiles.maki-update` checks for updates daily while logged in; if a
download or build fails, the previous profile remains available.

Run `bash ~/Projects/dotfiles/scripts/update-maki.sh` to update immediately.
Launchd writes output to `~/.local/state/maki-update.log`.
