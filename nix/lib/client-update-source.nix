# The native installer ignores pack-level side overrides for raw files.
# Serve a client projection at the existing URL, including for old imports.
{
  runCommand,
  python3,
  sources,
}:
if (sources.pack.options.server-only-overrides or []) == []
then sources.src
else
  runCommand "retirement-client-update-source" {
    nativeBuildInputs = [python3];
  } ''
    mkdir -p "$out"
    cp -r ${sources.src}/. "$out/"
    chmod -R u+w "$out"
    python3 ${./client-update-source.py} "$out"
  ''
