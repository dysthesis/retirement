#!/usr/bin/env bash
# Rebuild EMI with the resolved-ingredient repair and baked stack sharing (JDK 21); refresh pack hashes separately.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
source_commit=322171ee1d85cb1809bb7afd23d432b685756247
jar=emi-1.1.24+retirement.2+1.21.1+neoforge.jar

git -C "$work" init --quiet
git -C "$work" fetch --quiet --depth=1 https://github.com/emilyploszaj/emi.git "$source_commit"
git -C "$work" checkout --quiet --detach FETCH_HEAD
test "$(git -C "$work" rev-parse HEAD)" = "$source_commit"
git -C "$work" apply "$root/scripts/emi.patch"
git -C "$work" apply "$root/scripts/emi-share-stacks.patch"
(
  cd "$work"
  RELEASE=true ./gradlew --no-daemon --max-workers=2 \
    -Pmod_version=1.1.24+retirement.2 -Penabled_platforms=neoforge \
    -Pneoforge_version=21.1.265 :neoforge:remapJar
  echo "91a36753943c5f5ef011b469413bec3c2897e5109eb778ba1992fbb40be96992  neoforge/build/libs/$jar" | sha256sum --check --strict
)
install -m644 "$work/neoforge/build/libs/$jar" "$root/packwiz/mods/$jar"
