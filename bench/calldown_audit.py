"""Showdowns we reached by only calling postflop: points by our final hand class on each board,
and by the street/size of the last bet we called. Kept cards from private_events (or by subtraction).
Usage: python bench/calldown_audit.py data/hands-<id>.jsonl.gz [max_tables]"""
import gzip, json, sys
from collections import defaultdict
import eval7
path = sys.argv[1]; limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
CAT = ["high", "pair", "2pair", "trips", "straight", "flush", "boat", "quads", "sflush"]
def cls(c, board):  # finer pair split: top pair+ vs weaker pair
    r = eval7.evaluate([eval7.Card(x) for x in c + board]); k = r >> 24
    if k == 1:
        br = sorted("23456789TJQKA".index(x[0]) for x in board)
        pr = [x[0] for x in c]
        pair_rank = next((x for x in "23456789TJQKA"[::-1] if (pr + [b[0] for b in board]).count(x) >= 2), None)
        if pair_rank and "23456789TJQKA".index(pair_rank) >= br[-1] and pair_rank in pr: return "toppair+"
        return "weakpair"
    return CAT[k]
ORDER = ["high", "weakpair", "toppair+", "2pair", "trips", "straight", "flush", "boat", "quads", "sflush"]
f = gzip.open(path, "rt"); f.readline()
agg = defaultdict(lambda: [0, 0.0]); bylast = defaultdict(lambda: [0, 0.0]); tables = 0
while tables < limit:
    pub = f.readline()
    if not pub: break
    t = json.loads(pub); me = json.loads(f.readline())["you"]; s = me["seat"]
    if t["fillers"][s]: continue
    tables += 1
    kept_by_hand = {pe["hand"]: pe["cards"] for pe in me.get("private_events", []) if pe.get("kind") == "kept"}
    for hi, h in enumerate(t["hands"]):
        if h["stacks_before"][s] == 0: continue
        ev = h["events"]
        if not any(e["kind"] == "show" and e.get("seat") == s for e in ev): continue
        b1, b2 = [], []; street = 0; we_bet = False; last = None; pot = sum(x for x in [0])
        for e in ev:
            if e["kind"] == "board":
                if e.get("amount", 1) == 1: street += 1; b1 += e.get("cards", [])
                else: b2 += e.get("cards", [])
                continue
            if street >= 1 and e.get("seat") == s:
                if e["kind"] == "raise": we_bet = True
                if e["kind"] == "call": last = (street, e.get("amount", 0))
        if we_bet or last is None or len(b1) < 5 or len(b2) < 5: continue
        kept = kept_by_hand.get(hi + 1)
        if not kept:
            shown = next((e.get("cards") for e in ev if e["kind"] == "show" and e.get("seat") == s), None)
            kept = shown
        if not kept or len(kept) != 2: continue
        c1, c2 = cls(kept, b1), cls(kept, b2)
        lo, hi_ = sorted((c1, c2), key=ORDER.index)
        d = h["equity_after"][s] - h["equity_before"][s]
        for key in ((lo, hi_), (lo, "*")):
            agg[key][0] += 1; agg[key][1] += d
        bb = h["blinds"][1]
        st = {1: "flop", 2: "turn", 3: "river"}.get(last[0], "?")
        bylast[st][0] += 1; bylast[st][1] += d
print(f"tables={tables}. Showdowns reached by only calling postflop.")
print("By weaker-board class (all stronger boards):")
for (lo, hi_), (n, d) in sorted(agg.items(), key=lambda kv: ORDER.index(kv[0][0])):
    if hi_ == "*": print(f"  weaker={lo:9} n={n:6d} pts/table={d/tables:+.3f} per hand={d/n:+.3f}")
print("By (weaker, stronger) board class, n>=200:")
for (lo, hi_), (n, d) in sorted(agg.items(), key=lambda kv: kv[1][1]):
    if hi_ != "*" and n >= 200: print(f"  {lo:9}/{hi_:9} n={n:6d} pts/table={d/tables:+.3f} per hand={d/n:+.3f}")
print("By street of our last call:")
for k, (n, d) in bylast.items(): print(f"  {k:6} n={n:6d} pts/table={d/tables:+.3f} per hand={d/n:+.3f}")
