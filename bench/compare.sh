#!/usr/bin/env bash
# Matched-seed comparison. Each hero dir takes the same 8-seat mix vs the example bots;
# raw JSON goes to bench/results/<seed>-<name>.json, a summary to stdout.
# Usage: bench/compare.sh SEED TABLES HERO_DIR...   (dirs relative to starter-kit/)
set -e; cd ~/work/starter-kit
seed=$1; tables=$2; shift 2
O="examples/check_or_fold examples/check_or_fold examples/check_or_fold examples/check_or_fold examples/min_raiser examples/min_raiser examples/min_raiser"
for B in "$@"; do
  out=../bench/results/$seed-$(basename "$(realpath "$B")").json
  .venv/bin/poker-agent play $B $O --tables $tables --seed $seed --no-history > "$out"
  .venv/bin/python ../bench/summary.py "$out"
done
