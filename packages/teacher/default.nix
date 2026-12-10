{ pkgs }:
let
  version = "0.1.0";
  src = pkgs.fetchzip {
    url = "https://github.com/mkubasz/unbrainrot/archive/f7c1565de079436cf8d13caaa0f049d7c388c19f.tar.gz";
    hash = "sha256-ISYkTTD5/BefhQlXqn5Vp5CAsK9gNKRI7+atCwC3qaw=";
  };
  node = pkgs.stdenvNoCC.mkDerivation {
    pname = "teacher-nodejs";
    version = "26.13.0";
    src = pkgs.fetchurl {
      url = "https://nodejs.org/dist/v26.13.0/node-v26.13.0-darwin-arm64.tar.gz";
      hash = "sha256-04vV5aLdzmu7XOReRuIIM32k1R//5hHlZ/0yBz1kOfY=";
    };
    installPhase = ''
      mkdir -p "$out/bin"
      cp bin/node "$out/bin/node"
    '';
    dontStrip = true;
  };
  lock = builtins.fromJSON (builtins.readFile "${src}/package-lock.json");
  dependencyNames = [
    "@duckdb/node-api"
    "@duckdb/node-bindings"
    "@duckdb/node-bindings-darwin-arm64"
    "detect-libc"
  ];
  dependencies = map (name:
    let
      entry = lock.packages."node_modules/${name}";
      archive = pkgs.fetchurl { url = entry.resolved; hash = entry.integrity; };
    in ''
      mkdir -p "$out/lib/teacher/node_modules/${name}"
      tar -xzf ${archive} --strip-components=1 -C "$out/lib/teacher/node_modules/${name}"
    ''
  ) dependencyNames;
in
assert pkgs.stdenv.hostPlatform.system == "aarch64-darwin";
pkgs.stdenvNoCC.mkDerivation {
  pname = "teacher";
  inherit version src;
  nativeBuildInputs = [ pkgs.makeWrapper ];
  dontBuild = true;
  dontStrip = true;
  installPhase = ''
    runHook preInstall
    mkdir -p "$out/lib/teacher" "$out/bin"
    cp -R src shared extension .output package.json "$out/lib/teacher/"
    ${builtins.concatStringsSep "\n" dependencies}
    makeWrapper ${node}/bin/node "$out/bin/teacher" \
      --add-flags "$out/lib/teacher/src/cli/main.ts"
    cat > "$out/bin/teacher-open-chrome" <<'SCRIPT'
    #!/bin/sh
    set -eu
    exec /usr/bin/open -a 'Google Chrome' "$3"
    SCRIPT
    chmod +x "$out/bin/teacher-open-chrome"
    runHook postInstall
  '';
  doInstallCheck = true;
  installCheckPhase = ''
    "$out/bin/teacher" help > /dev/null
    ${node}/bin/node --input-type=module -e '
      import { createRequire } from "node:module";
      const require = createRequire(process.argv[1]);
      const { DuckDBInstance } = require("@duckdb/node-api");
      const db = await DuckDBInstance.create(":memory:");
      const connection = await db.connect();
      const result = await connection.runAndReadAll("SELECT 42 AS answer");
      if (result.getRowObjects()[0].answer !== 42) throw new Error("DuckDB smoke test failed");
      connection.closeSync();
      db.closeSync();
    ' "$out/lib/teacher/package.json"
  '';
  meta = {
    description = "Local learning catalogue, server and Chrome extension";
    homepage = "https://github.com/mkubasz/unbrainrot";
    mainProgram = "teacher";
    platforms = [ "aarch64-darwin" ];
  };
}
