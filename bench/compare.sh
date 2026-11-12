#!/usr/bin/env bash
# Matched-seed comparison: each hero dir takes the same 8-seat mix vs the example bots.
# Usage: bench/compare.sh SEED TABLES HERO_DIR...   (dirs relative to starter-kit/)
set -e; cd ~/work/starter-kit
seed=$1; tables=$2; shift 2
O="examples/check_or_fold examples/check_or_fold examples/check_or_fold examples/check_or_fold examples/min_raiser examples/min_raiser examples/min_raiser"
for B in "$@"; do
  echo "== hero=$B seed=$seed tables=$tables"
  .venv/bin/poker-agent play $B $O --tables $tables --seed $seed --no-history | python3 -c '
import json,sys; d=json.load(sys.stdin)
for k,v in d["bots"].items(): print(f"{k:18} pts={v[\"average_points\"]:6.2f} failed={v[\"failed_decisions\"]} places={dict(sorted(v[\"places\"].items()))}")'
done
