# Repack only the pinned release; no source compilation or Gradle dependencies.
{
  fetchurl,
  runCommand,
  python3,
  sha256,
}: let
  mod = builtins.fromTOML (builtins.readFile ../../packwiz/mods/vanillabackport.pw.toml);
  release = fetchurl {
    inherit (mod.download) url;
    outputHashAlgo = mod.download.hash-format;
    outputHash = mod.download.hash;
  };
in
  assert builtins.isString sha256 && builtins.match "[0-9a-f]{64}" sha256 != null;
    runCommand "retirement-vanillabackport.jar" {
      nativeBuildInputs = [python3];
      outputHashMode = "flat";
      outputHashAlgo = "sha256";
      outputHash = sha256;
      preferLocalBuild = false;
      allowSubstitutes = true;
    } ''
      python3 ${../../scripts/repack-vanillabackport.py} ${release} "$out"
    ''
