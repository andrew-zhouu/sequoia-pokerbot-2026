#!/usr/bin/env bash
# Stop the current v5 benchmark queue and run v5s on x2/x3 first, then v5d/v5b on all seeds.
pkill -f "for s in x1 x2 x3"
pkill -f "bench/mix.sh"
pkill -f "poker-agent play"
pkill -f "poker_agent_sdk.guest"
sleep 2
cd ~/work/bench/results && rm -f mix-x1-v5d.json
{
  ~/work/bench/mix.sh x2 200 v5s
  ~/work/bench/mix.sh x3 200 v5s
  echo V5S_DONE
  for s in x1 x2 x3; do ~/work/bench/mix.sh $s 200 v5d v5b; done
  echo DONE
} > v5run2.txt 2>&1
