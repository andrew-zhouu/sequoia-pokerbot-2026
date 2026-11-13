#!/usr/bin/env bash
# Materialise sparring bots for bench/ab.py into DIR (default bench/bots): old versions from git plus the field clones.
# Usage: bench/setup_bots.sh [DIR]
set -euo pipefail
cd "$(dirname "$0")/.."
D="${1:-bench/bots}"
put() { mkdir -p "$D/$1"; git show "$2:bot/agent.py" > "$D/$1/agent.py"; }
put v1 f065577    # S001 tight baseline
put v2 ce793cb    # S002
put v3 e16e08b    # S003 v3b
put s4 ead73e8    # S004 hybrid (round 6: 14.31)
put s5b 8854958   # S005 (rounds 7-8: 15.30)
put s6 2c1148c    # S006 wildcard
for c in tag med station maniac; do mkdir -p "$D/$c"; cp "bench/clones/$c/agent.py" "$D/$c/agent.py"; done
echo "bots in $D: $(ls "$D" | tr '\n' ' ')"
