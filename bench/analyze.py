"""Analyze a downloaded round: our places/points, fallbacks, preflop tendencies by players left.
Usage: python bench/analyze.py data/hands-<id>.jsonl.gz"""
import gzip, json, sys
from collections import Counter, defaultdict

def stream(path):
    with gzip.open(path, "rt") as f:
        header = json.loads(f.readline())
        while True:
            pub = f.readline()
            if not pub: break
            yield header, json.loads(pub), json.loads(f.readline())["you"]

def bucket(n): return "8-7" if n >= 7 else "6-5" if n >= 5 else "4-3" if n >= 3 else "HU"

for path in sys.argv[1:]:
    places, points, tables, auto = Counter(), [], 0, 0
    pf = defaultdict(Counter)          # bucket -> counter of preflop situations
    chips = defaultdict(int)           # street where hand ended for us -> net chips (in BB)
    bust_hands = []
    entries = None
    for header, t, me in stream(path):
        seat = me["seat"]
        if t["fillers"][seat]: continue
        tables += 1; auto += len(me["automatic"])
        hands = t["hands"]
        last = hands[-1]
        points.append(last["equity_after"][seat])
        # Place: alive at end ranked by stack; busted ranked by bust hand (later = better).
        bust_at = {}
        for i, h in enumerate(hands):
            for s, (a, b) in enumerate(zip(h["stacks_before"], h["stacks_after"])):
                if a > 0 and b == 0: bust_at[s] = (i, a)
        n = len(t["seats"])
        order = sorted(range(n), key=lambda s: (s not in bust_at, last["stacks_after"][s] if s not in bust_at else 0,
                                               bust_at.get(s, (10**9, 0))), reverse=True)
        place = order.index(seat) + 1
        places[place] += 1
        for i, h in enumerate(hands):
            if h["stacks_before"][seat] == 0: continue
            alive = sum(1 for x in h["stacks_before"] if x > 0)
            bb = h["blinds"][1]; b = bucket(alive)
            raised_before = False; acted = False; street = "pre"; mine = None
            for e in h["events"]:
                k = e["kind"]
                if k == "board": street = "post"; continue
                if street != "pre" or k not in ("fold", "check", "call", "raise"): continue
                if e.get("seat") == seat and not acted:
                    acted = True
                    allin = k == "raise" and e.get("amount", 0) >= h["stacks_before"][seat]
                    pf[b]["hands"] += 1
                    pf[b]["vpip"] += k in ("call", "raise")
                    if raised_before:
                        pf[b]["faced_raise"] += 1
                        pf[b]["fold_vs_raise"] += k == "fold"
                        pf[b]["call_vs_raise"] += k == "call"
                        pf[b]["reraise"] += k == "raise"
                    else:
                        pf[b]["unopened"] += 1
                        pf[b]["open_raise"] += k == "raise"
                        pf[b]["limp"] += k == "call"
                    pf[b]["jam"] += allin
                elif k == "raise" and e.get("seat") != seat:
                    raised_before = True
            net = (h["stacks_after"][seat] - h["stacks_before"][seat]) / bb
            ended = "pre" if not any(e["kind"] == "board" for e in h["events"]) else "post"
            chips[(b, ended)] += net
            if h["stacks_after"][seat] == 0 and h["stacks_before"][seat] > 0:
                bust_hands.append((b, round(h["stacks_before"][seat] / bb, 1)))
    print(f"===== {path}")
    print(f"tables={tables} avg_points={sum(points)/max(1,len(points)):.2f} automatic_actions={auto}")
    print("places:", " ".join(f"{p}:{100*places[p]/tables:4.1f}%" for p in sorted(places)))
    print(f"{'left':5} {'hands':>6} {'VPIP':>6} {'open%':>6} {'limp%':>6} {'fold/r%':>7} {'call/r%':>7} {'3b%':>5} {'jam%':>5}")
    for b in ("8-7", "6-5", "4-3", "HU"):
        c = pf[b]; u = max(1, c["unopened"]); r = max(1, c["faced_raise"]); h = max(1, c["hands"])
        print(f"{b:5} {c['hands']:6d} {100*c['vpip']/h:6.1f} {100*c['open_raise']/u:6.1f} {100*c['limp']/u:6.1f} "
              f"{100*c['fold_vs_raise']/r:7.1f} {100*c['call_vs_raise']/r:7.1f} {100*c['reraise']/r:5.1f} {100*c['jam']/h:5.1f}")
    print("net BB per table by (players left, hand ended):")
    for k in sorted(chips): print(f"  {k}: {chips[k]/tables:+.1f}")
    bs = Counter(b for b, _ in bust_hands)
    print("busts by players-left:", dict(bs), " median stack at bust (BB):",
          sorted(x for _, x in bust_hands)[len(bust_hands)//2] if bust_hands else None)
