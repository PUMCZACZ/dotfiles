{ pkgs, ... }:
let
  mago = import ../../packages/mago { inherit pkgs; };
in
{
  home.packages = [
    pkgs.colima
    pkgs.just
    mago
    pkgs.ngrok
  ];
}
