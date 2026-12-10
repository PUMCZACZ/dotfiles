{ pkgs, ... }:
{
  # Python toolchain: newest stable CPython in the pinned nixpkgs, plus uv for project environments.
  home.packages = [
    pkgs.python314
    pkgs.uv
  ];
}
