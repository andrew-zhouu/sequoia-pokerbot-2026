#!/usr/bin/env bash
# Head-to-head: 4 seats of A vs 4 seats of B per 8-player table, matched seed.
# Usage: bench/h2h.sh SEED TABLES A_DIR B_DIR   (dirs relative to starter-kit/)
set -e; cd ~/work/starter-kit
seed=$1; tables=$2; A=$3; B=$4
out=../bench/results/h2h-$seed.json
.venv/bin/poker-agent play $A $A $A $A $B $B $B $B --tables $tables --seed $seed --no-history > "$out"
.venv/bin/python - "$out" <<'PY'
import json, sys; d = json.load(open(sys.argv[1]))
groups = {}
for k, v in d["bots"].items():
    g = groups.setdefault(k.split("#")[0], {"pts": [], "places": {}})
    g["pts"].append(v["average_points"])
    for p, c in v["places"].items(): g["places"][p] = g["places"].get(p, 0) + c
    print(f"{k:10} pts={v['average_points']:6.2f} failed={v['failed_decisions']}")
for name, g in groups.items():
    tot = sum(g["places"].values())
    pl = " ".join(f"{i}:{100*g['places'].get(str(i),0)/tot:4.1f}%" for i in range(1, 9))
    print(f"GROUP {name:4} avg pts/seat={sum(g['pts'])/len(g['pts']):6.2f}  {pl}")
PY
