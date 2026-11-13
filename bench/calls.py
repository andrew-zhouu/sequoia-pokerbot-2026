"""Our preflop calls vs an all-in (shove), and our busts: aggregated. Streams the file.
Usage: python bench/calls.py data/hands-<id>.jsonl.gz [max_tables]"""
import gzip, json, sys
from collections import Counter, defaultdict
path = sys.argv[1]; limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
f = gzip.open(path, "rt"); json.loads(f.readline())
calls = defaultdict(lambda: [0, 0, 0.0])   # (players, our depth) -> [n, busted, net BB]
busts = Counter(); bust_depth = Counter(); tables = 0
def d(x): return "<=8" if x <= 8 else "8-15" if x <= 15 else "15-30" if x <= 30 else ">30"
while tables < limit:
    pub = f.readline()
    if not pub: break
    t = json.loads(pub); me = json.loads(f.readline())["you"]; tables += 1
    if t["fillers"][me["seat"]]: continue
    s = me["seat"]
    for h in t["hands"]:
        sb = h["stacks_before"]; bb = h["blinds"][1]
        if sb[s] == 0: continue
        alive = sum(1 for x in sb if x > 0); pc = "HU" if alive == 2 else "3-4" if alive <= 4 else "5+"
        jam = None; how = None
        for e in h["events"]:
            if e["kind"] == "board": break
            if e["kind"] == "raise" and jam is None and e.get("amount", 0) >= sb[e["seat"]]:
                jam = e["seat"]
            elif jam is not None and e.get("seat") == s and e["kind"] in ("call", "raise", "fold"):
                how = e["kind"]; break
            elif e.get("seat") == s and e["kind"] in ("call", "raise", "fold", "check"):
                how = "acted_before"
        if jam is not None and jam != s and how in ("call", "raise"):
            c = calls[(pc, d(sb[s] / bb))]
            c[0] += 1; c[1] += h["stacks_after"][s] == 0; c[2] += (h["stacks_after"][s] - sb[s]) / bb
        if h["stacks_after"][s] == 0:
            cause = ("called_shove" if (jam is not None and jam != s and how in ("call", "raise"))
                     else "our_shove" if jam == s else "postflop/other")
            busts[(pc, cause)] += 1; bust_depth[d(sb[s] / bb)] += 1
print(f"tables={tables}")
print("Our calls vs a preflop shove: (players, our stack BB) n, bust%, avg net BB")
for k in sorted(calls):
    n, b, net = calls[k]; print(f"  {k}: n={n:6d} bust={100*b/n:5.1f}% avg_net={net/n:+6.2f}")
tot = sum(busts.values())
print(f"Busts: {tot}  by (players, cause):")
for k, v in sorted(busts.items(), key=lambda x: -x[1]): print(f"  {k}: {v} ({100*v/tot:.1f}%)")
print("Stack depth (BB) at start of bust hand:", dict(bust_depth))
