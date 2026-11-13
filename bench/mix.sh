#!/usr/bin/env bash
# Hero vs a fixed realistic mix (tight v1, aggressive v2, field-like x3, maniac x2), matched seed.
# Usage: bench/mix.sh SEED TABLES HERO_NAME...   (names of dirs under bench/)
set -e; cd ~/work/starter-kit
seed=$1; tables=$2; shift 2
O="../bench/v1 ../bench/v2 ../bench/field ../bench/field ../bench/field ../bench/maniac ../bench/maniac"
for H in "$@"; do
  mkdir -p ../bench/hero-$H && cp ../bench/$H/agent.py ../bench/hero-$H/agent.py
  out=../bench/results/mix-$seed-$H.json
  .venv/bin/poker-agent play ../bench/hero-$H $O --tables $tables --seed $seed --no-history > "$out"
  .venv/bin/python ../bench/summary.py "$out" | grep -E "^==|hero-"
done
