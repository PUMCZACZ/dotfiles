{ pkgs }:
pkgs.stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "mago";
  version = "1.62.0";

  src = pkgs.fetchurl {
    url = "https://github.com/carthage-software/mago/releases/download/${finalAttrs.version}/mago-${finalAttrs.version}-aarch64-apple-darwin.tar.gz";
    hash = "sha256-gxLOuwqz7g6Ns3tDcUbzdbncNt3FofzdzUi3VrAxrC0=";
  };

  dontBuild = true;
  dontStrip = true;

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/bin"
    install -m 0755 mago "$out/bin/mago"
    runHook postInstall
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    "$out/bin/mago" --version
  '';

  strictDeps = true;

  meta = {
    description = "Toolchain for PHP: linter, formatter, static analyzer, and architectural guard";
    homepage = "https://carthage.software/";
    license = with pkgs.lib.licenses; [
      asl20
      mit
    ];
    mainProgram = "mago";
    platforms = [ "aarch64-darwin" ];
  };
})
