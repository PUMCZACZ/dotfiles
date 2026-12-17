{ pkgs }:
let
  version = pkgs.lib.strings.fileContents ./src/VERSION;
  # Diagrams in brief.html render offline from this copy (CDN is only the fallback).
  # Keep the version in step with MERMAID_VERSION in scripts/render_brief.py.
  mermaid = pkgs.fetchurl {
    url = "https://cdn.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.min.js";
    sha256 = "0808z4r3r38d586hf1cngyda5ll5qm3r226i20889vlk9gyr6llv";
  };
  # The transition engine: every move of a ticket goes through this binary (engine/).
  engine = pkgs.buildGoModule {
    pname = "specflow";
    inherit version;
    src = ./engine;
    vendorHash = "sha256-g+yaVIx4jxpAQ/+WrGKxhVeliYx7nLQe/zsGpxV4Fn4=";
    ldflags = [
      "-s"
      "-w"
      "-X main.Version=${version}"
    ];
    nativeCheckInputs = [ pkgs.git ];
    meta.mainProgram = "specflow";
  };
in
pkgs.stdenvNoCC.mkDerivation {
  pname = "spec-flow";
  inherit version;

  src = ./src;

  nativeCheckInputs = [
    pkgs.zsh
    pkgs.git
    pkgs.python3
    pkgs.ast-grep
  ];
  doCheck = true;
  checkPhase = ''
    runHook preCheck
    chmod +x scripts/*.sh scripts/*.py
    export SPEC_FLOW_REQUIRE_AST_GREP=1
    export SPECFLOW_BIN=${engine}/bin/specflow
    bash scripts/flow.test.sh
    zsh scripts/flow.test.sh
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    root="$out/share/spec-flow"
    mkdir -p "$root/skill/scripts" "$root/skill/references" "$root/skill/brief/vendor" "$root/skill/bin" "$root/commands" "$out/bin"
    cp ${engine}/bin/specflow "$root/skill/bin/specflow"
    ln -s "$root/skill/bin/specflow" "$out/bin/specflow"
    cp SKILL.md INSTALL.md DESCRIPTION.md VERSION CHANGELOG.md "$root/skill/"
    cp scripts/*.sh scripts/*.py "$root/skill/scripts/"
    chmod +x "$root/skill/scripts/"*.sh "$root/skill/scripts/"*.py
    cp references/* "$root/skill/references/"
    cp -r entrypoints "$root/skill/"
    cp brief/index.html brief/brief.css brief/brief.js "$root/skill/brief/"
    cp ${mermaid} "$root/skill/brief/vendor/mermaid.min.js"
    substituteInPlace "$root/skill/scripts/rules.py" \
      --replace-fail 'AST_GREP = "ast-grep"' 'AST_GREP = "${pkgs.ast-grep}/bin/ast-grep"'
    cp commands/*.md "$root/commands/"
    for command in "$root"/commands/*.md; do
      name=$(basename "$command" .md)
      mkdir -p "$root/skills/$name"
      awk -v name="$name" 'NR == 1 { print; print "name: " name; next } { print }' "$command" > "$root/skills/$name/SKILL.md"
      printf '\nBefore executing, read ~/.agents/skills/spec-flow/SKILL.md in full and follow its references.\n' >> "$root/skills/$name/SKILL.md"
    done
    runHook postInstall
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    root="$out/share/spec-flow"
    test "$(find "$root/skills" -name SKILL.md | wc -l)" -eq 11
    python3 -m json.tool "$root/skill/references/models.json" >/dev/null
    test -x "$root/skill/scripts/render_brief.py"
    test "$("$root/skill/bin/specflow" version)" = "${version}"
    "$root/skill/bin/specflow" workflow lint
    test -x "$out/bin/specflow"
    test -f "$root/skill/references/workflow.md"
    test -x "$root/skill/scripts/brief_server.py"
    test -f "$root/skill/brief/index.html"
    test -f "$root/skill/brief/brief.css"
    test -f "$root/skill/brief/brief.js"
    test -s "$root/skill/brief/vendor/mermaid.min.js"
    grep -q 'MERMAID_VERSION = "12.4.1"' "$root/skill/scripts/render_brief.py"
    test -x "$root/skill/scripts/resolve_model.py"
    test -x "$root/skill/scripts/rules.py"
    test -f "$root/skill/references/rules.md"
    test -x "$root/skill/scripts/feature_map.py"
    test -x "$root/skill/scripts/decisions.py"
    test -x "$root/skill/scripts/test_catches.py"
    test -x "$root/skill/scripts/tasks.py"
    test -x "$root/skill/scripts/upgrade.py"
    test "$(cat "$root/skill/VERSION")" = "${version}"
    grep -q "^## ${version}" "$root/skill/CHANGELOG.md"
    test -f "$root/skill/references/tasks.md"
    test -f "$root/skill/references/decisions.md"
    test -f "$root/skill/references/feature-map.md"
    test "$(find "$root/skill/entrypoints" -name '*.yml' | wc -l)" -ge 4
    grep -q '${pkgs.ast-grep}/bin/ast-grep' "$root/skill/scripts/rules.py"
    for command in "$root"/commands/*.md; do
      name=$(basename "$command" .md)
      grep -qx "name: $name" "$root/skills/$name/SKILL.md"
      grep -q '^description:' "$root/skills/$name/SKILL.md"
      grep -q '~/.agents/skills/spec-flow/SKILL.md' "$root/skills/$name/SKILL.md"
    done
  '';

  meta = {
    description = "Local-first, visual, provider-agnostic Spec Flow commands and agent skills";
    platforms = pkgs.lib.platforms.unix;
  };
}
