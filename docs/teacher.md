# Teacher (unbrainrot) on this Mac

Teacher consists of a local CLI/server with a DuckDB database, a web interface,
and a Chrome extension. The extension provides the learning timer, XP,
reminders and YouTube progress for videos added to the catalogue.

## Everyday use

1. Run `teacher open` in a terminal. It starts the server if needed and opens
   the authenticated interface in Google Chrome at `http://127.0.0.1:47631`.
2. Open a learning page or YouTube video, click the pinned green Teacher icon,
   then **Dodaj tę kartę**. Refresh existing YouTube tabs after the first install.
3. Use **Start** in the extension's side panel to begin a learning session;
   stop it in the same panel. Browse the catalogue through **Galeria** in the web UI.

`teacher status` reports server/extension contact; `teacher stop` stops the server.
The server is not configured to start at macOS login. The initial catalogue is empty.
No existing bookmarks were imported.

## Installation and files

- Nix package: `packages/teacher/default.nix`, exported as `.#teacher`.
- Installed using `nix profile add --impure path:/Users/pawelcebernik/Projects/dotfiles#teacher`.
- Upstream commit: `f7c1565de079436cf8d13caaa0f049d7c388c19f` (Teacher 0.1.0).
- Runtime: Node 26.13.0 and locked DuckDB dependencies; Apple Silicon macOS only.
- Data/config: `~/Library/Application Support/teacher/`.
- Chrome loads the unpacked extension from
  `~/.local/share/teacher/.output/chrome-mv3`.
- Writable extension sources/token: `~/.local/share/teacher/extension`.

The package uses the upstream committed browser/UI builds. Chrome's unpacked
extension is a separate writable copy: a future Nix package upgrade does not
automatically update it. Preserve its local token when updating the extension.

## Local adaptations and limitations

The configured opener uses Chrome instead of upstream's hardcoded Dia arguments.
Some upstream CLI messages still mention Dia. Obsidian export is disabled because
upstream points to the author's personal vault path. `teacher status` labels any
database with export disabled as “QA database”; this is the real local database.
Import sources point into the local data directory rather than the author's files.

Verified: Nix build/install checks, native DuckDB query, database setup/FTS,
web UI, enabled extension, side panel, and extension contact with the server.
YouTube playback accounting and the full upstream test suite were not exercised.
