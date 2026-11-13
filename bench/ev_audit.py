"""Tournament-point (ICM equity) change for our seat, by our first preflop decision type.
Uses each hand's equity_before/equity_after (expected points). Includes luck; large samples.
Usage: python bench/ev_audit.py data/hands-<id>.jsonl.gz [max_tables]"""
import gzip, json, sys
from collections import defaultdict
path = sys.argv[1]; limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
f = gzip.open(path, "rt"); f.readline()
agg = defaultdict(lambda: [0, 0.0, 0])  # key -> [n, sum dEq, reached flop]
tables = 0
def A(n): return "HU" if n == 2 else "3-4" if n <= 4 else "5-6" if n <= 6 else "7-8"
def D(x): return "<=8" if x <= 8 else "8-15" if x <= 15 else "15-30" if x <= 30 else ">30"
while tables < limit:
    pub = f.readline()
    if not pub: break
    t = json.loads(pub); me = json.loads(f.readline())["you"]
    s = me["seat"]
    if t["fillers"][s]: continue
    tables += 1
    for h in t["hands"]:
        sb = h["stacks_before"]
        if sb[s] == 0 or "equity_before" not in h: continue
        bb = h["blinds"][1]; alive = sum(1 for x in sb if x > 0)
        deq = h["equity_after"][s] - h["equity_before"][s]
        flop = any(e["kind"] == "board" for e in h["events"])
        raises = []; first = None
        for e in h["events"]:
            if e["kind"] == "board": break
            if e.get("seat") == s and e["kind"] in ("fold", "check", "call", "raise"):
                first = e; break
            if e["kind"] == "raise": raises.append(e)
        if first is None: continue  # everyone folded to our big blind
        k = first["kind"]; depth = D(sb[s] / bb)
        allin = k == "raise" and first.get("amount", 0) >= sb[s]
        jam_before = any(r.get("amount", 0) >= sb[r["seat"]] for r in raises)
        if not raises:
            cat = ("first-in shove" if allin else "first-in raise" if k == "raise" else
                   "limp" if k == "call" else "fold/check unopened")
        elif jam_before:
            cat = "call a shove" if k in ("call", "raise") else "fold to a shove"
        elif len(raises) == 1:
            cat = ("re-shove over open" if allin else "3-bet" if k == "raise" else
                   "call an open" if k == "call" else "fold to an open")
        else:
            cat = "vs 3-bet+: " + ("continue" if k in ("call", "raise") else "fold")
        for key in ((cat, A(alive), depth), (cat, A(alive), "all"), (cat, "all", "all")):
            c = agg[key]; c[0] += 1; c[1] += deq; c[2] += flop
print(f"tables={tables}. dEq = change in expected tournament points (ICM), summed per table.")
print(f"{'decision':24} {'alive':5} {'depth':6} {'n':>7} {'pts/table':>9} {'pts/decision':>12} {'flop%':>6}")
rows = sorted(agg.items(), key=lambda kv: kv[1][1])
for (cat, a, d), (n, s_, fl) in rows:
    if a == "all" and d == "all":
        print(f"{cat:24} {a:5} {d:6} {n:7d} {s_/tables:+9.3f} {s_/n:+12.4f} {100*fl/n:6.1f}")
print("--- by players alive (|pts/table| >= 0.15):")
for (cat, a, d), (n, s_, fl) in rows:
    if a != "all" and d == "all" and abs(s_ / tables) >= 0.15:
        print(f"{cat:24} {a:5} {d:6} {n:7d} {s_/tables:+9.3f} {s_/n:+12.4f} {100*fl/n:6.1f}")
print("--- by alive and depth (|pts/table| >= 0.25):")
for (cat, a, d), (n, s_, fl) in rows:
    if a != "all" and d != "all" and abs(s_ / tables) >= 0.25:
        print(f"{cat:24} {a:5} {d:6} {n:7d} {s_/tables:+9.3f} {s_/n:+12.4f} {100*fl/n:6.1f}")
