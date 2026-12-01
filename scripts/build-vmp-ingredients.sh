#!/usr/bin/env bash
# Preserve VMP's other optimisations; restore NeoForge's custom-ingredient semantics.
# Requires Python 3 with TLS and zlib. Stages a JAR; never edits a running installation.
set -euo pipefail
scripts="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
output="${1:?Usage: build-vmp-ingredients.sh OUTPUT_DIRECTORY}"
mkdir -p -- "$output"
output="$(realpath -- "$output")"
work="$(mktemp -d "$output/.vmp-ingredients.XXXXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT

python3 - "$work/release.jar" <<'PY'
import sys
import urllib.request

url = "https://cdn.modrinth.com/data/Qm8qDPDy/versions/21419Ub4/vmp-neoforge-mc1.21.1-0.2.0%2Bbeta.7-neoforge.jar"
with urllib.request.urlopen(url, timeout=60) as response, open(sys.argv[1], "wb") as output:
    output.write(response.read())
PY
artifact=vmp-neoforge-mc1.21.1-0.2.0+beta.7-neoforge.retirement.1.jar
python3 "$scripts/repack-vmp.py" "$work/release.jar" "$work/$artifact"
install -m644 -- "$work/$artifact" "$output/$artifact"
sha256sum -- "$output/$artifact"
