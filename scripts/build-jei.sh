#!/usr/bin/env bash
# Bound JEI's static TypedItemStack cache; keep every other payload.
# Requires Python 3 with TLS and zlib. Stages a JAR; never edits a running installation.
set -euo pipefail
scripts="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
output="${1:?Usage: build-jei.sh OUTPUT_DIRECTORY}"
mkdir -p -- "$output"
output="$(realpath -- "$output")"
work="$(mktemp -d "$output/.jei.XXXXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT

python3 - "$work/release.jar" <<'PY'
import sys
import urllib.request

url = "https://cdn.modrinth.com/data/u6dRKJwZ/versions/xeGtmWrM/jei-1.21.1-neoforge-19.52.0.424.jar"
with urllib.request.urlopen(url, timeout=60) as response, open(sys.argv[1], "wb") as output:
    output.write(response.read())
PY
artifact=jei-1.21.1-neoforge-19.52.0.424+retirement.1.jar
python3 "$scripts/repack-jei.py" "$work/release.jar" "$work/$artifact"
install -m644 -- "$work/$artifact" "$output/$artifact"
sha256sum -- "$output/$artifact"
