#!/usr/bin/env bash
# Teammate's S004 vs v5s: same mixed field and seeds as v5s, then two 4v4 head-to-heads.
cd ~/work/bench/results
{
  for s in x1 x2 x3; do ~/work/bench/mix.sh $s 200 s004; done
  echo MIX_DONE
  ~/work/bench/h2h.sh h5 200 ../bench/s004 ../bench/v5s
  ~/work/bench/h2h.sh h6 200 ../bench/s004 ../bench/v5s
  echo DONE
} > s004run.txt 2>&1
