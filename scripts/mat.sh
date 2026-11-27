#!/usr/bin/env bash
# Ask Eclipse MAT one question about a Java heap dump, and print the answer as CSV.
#
# Usage:
#   scripts/mat.sh DUMP.hprof QUERY
#
# Useful queries:
#   'dominator_tree -groupBy BY_CLASS'           which classes keep the most memory alive
#   'show_retained_set xaero.map.region.MapRegion'
#                                                what those objects keep alive, per class
#   'oql "SELECT ... FROM ..."'                  free-form query (MAT stops after 500 rows)
#
# The first query on a dump is slow: MAT writes index files next to the dump (several GB).
# Each query waits until no benchmark is running, and runs at low priority.
set -euo pipefail

dump="$(realpath -- "${1:?give a heap dump (.hprof)}")"
query="${2:?give a MAT query, e.g. 'dominator_tree -groupBy BY_CLASS'}"

# MAT from nixpkgs unless $MAT points at an installation already.
mat="${MAT:-$(nix build --no-link --print-out-paths nixpkgs#eclipse-mat)}"

# MAT writes its answer to <dump>_Query/pages/*.csv. Remove an older answer first.
answer="${dump%.hprof}_Query"
rm -rf -- "$answer" "$answer.zip"

# The benchmark holds this lock while it runs; MAT is CPU and memory heavy.
bench_lock="$HOME/.cache/claude-retirement-scratch/bench/lock"
mkdir -p -- "$(dirname -- "$bench_lock")"

cd -- "$(dirname -- "$dump")"
if ! flock "$bench_lock" nice -19 \
  "$mat/mat/ParseHeapDump.sh" "$dump" -format=csv -unzip "-command=$query" org.eclipse.mat.api:query \
  -vmargs -Xmx"${MAT_HEAP:-24g}" > "$answer.log" 2>&1; then
  echo "MAT failed; the end of $answer.log:" >&2
  tail -5 -- "$answer.log" >&2
  exit 1
fi
cat -- "$answer"/pages/*.csv
