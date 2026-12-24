#!/usr/bin/env bash
# Drop VanillaBackport's per-call BlockTintCache leak; keep every other payload.
# Requires Python 3 with TLS and zlib. Stages a JAR; never edits a running installation.
set -euo pipefail
scripts="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
output="${1:?Usage: build-vanillabackport.sh OUTPUT_DIRECTORY}"
mkdir -p -- "$output"
output="$(realpath -- "$output")"
work="$(mktemp -d "$output/.vanillabackport.XXXXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT

python3 - "$work/release.jar" <<'PY'
import sys
import urllib.request

url = "https://cdn.modrinth.com/data/6xwxDTgf/versions/mGS7BxD4/VanillaBackport-neoforge-1.21.1-1.2.2.jar"
with urllib.request.urlopen(url, timeout=60) as response, open(sys.argv[1], "wb") as output:
    output.write(response.read())
PY
artifact=VanillaBackport-neoforge-1.21.1-1.2.2+retirement.1.jar
python3 "$scripts/repack-vanillabackport.py" "$work/release.jar" "$work/$artifact"
install -m644 -- "$work/$artifact" "$output/$artifact"
sha256sum -- "$output/$artifact"
