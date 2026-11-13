"""Decision-level postflop audit for our seat, heads-up spots only (no outcome selection where possible).
1) River facing a bet: calls go straight to showdown, so realized pot share vs price = EV of the call
   (chips, in bb), by our hand class (weaker/stronger board) and bet size. Folds counted in the same cells.
2) River, checked to us / first: bet vs check by hand class. Check EV observed when it checks through.
3) Flop as preflop raiser, first to bet: fold rate to our bet by size, vs break-even.
Usage: python bench/decision_audit.py data/hands-<id>.jsonl.gz [max_tables]"""
import gzip, json, sys
from collections import defaultdict
import eval7
path = sys.argv[1]; limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
R = "23456789TJQKA"
def cls(c, board):
    k = eval7.evaluate([eval7.Card(x) for x in c + board]) >> 24
    if k == 1:
        top = max(R.index(b[0]) for b in board)
        prs = [x for x in R if ([y[0] for y in c] + [b[0] for b in board]).count(x) >= 2 and x in [y[0] for y in c]]
        if prs and R.index(prs[-1]) >= top: return 2  # top pair or overpair
        return 1 if prs else 0  # weak pair / board pair only
    return {0: 0, 2: 3, 3: 4}.get(k, 5)  # 3 two pair, 4 trips, 5 straight+
NAME = ["nothing", "weakpair", "toppair", "2pair", "trips", "str+"]
def band(lo, hi):
    if lo >= 3: return "both 2pair+"
    if hi >= 4 and lo >= 2: return "nut-ish+toppair"
    if hi >= 4: return "nut-ish+weak"
    if hi >= 3 and lo >= 2: return "2pair+toppair"
    if hi >= 3: return "2pair+weak"
    if lo >= 2: return "toppair both"
    if hi >= 2: return "toppair+weak"
    return "weak both"
def size(fr): return "<1/3" if fr < 0.34 else "1/3-2/3" if fr < 0.67 else "2/3-1" if fr < 1.05 else ">pot"
f = gzip.open(path, "rt"); f.readline()
calls = defaultdict(lambda: [0, 0.0, 0]); folds = defaultdict(int)
rb = defaultdict(lambda: [0, 0.0]); rc = defaultdict(lambda: [0, 0.0]); cb = defaultdict(lambda: [0, 0])
tables = 0
while tables < limit:
    pub = f.readline()
    if not pub: break
    t = json.loads(pub); me = json.loads(f.readline())["you"]; s = me["seat"]
    if t["fillers"][s]: continue
    tables += 1
    kept = {pe["hand"]: pe["cards"] for pe in me.get("private_events", []) if pe.get("kind") == "kept"}
    for hn, h in enumerate(t["hands"], 1):
        sb = h["stacks_before"]
        if sb[s] == 0: continue
        bb = h["blinds"][1]; n = len(sb)
        contrib = [0] * n; rbet = [0] * n; street = 0; b1, b2 = [], []
        folded = {i for i in range(n) if sb[i] == 0}; pfa = None; flop_first = True
        wins = defaultdict(int)
        for e in h["events"]:
            if e["kind"] == "win": wins[e.get("seat")] += e.get("amount", 0)
        total_win = sum(wins.values()) or 1
        pending = None  # our river decision awaiting its consequences
        for e in h["events"]:
            k = e["kind"]; x = e.get("seat"); a = e.get("amount", 0)
            if k == "board":
                if a == 1: street += 1; b1 += e.get("cards", []); rbet = [0] * n
                else: b2 += e.get("cards", [])
                continue
            if k in ("blind", "ante"): contrib[x] += a; rbet[x] += a if k == "blind" else 0; continue
            if k not in ("fold", "check", "call", "raise") or x is None: continue
            live = [i for i in range(n) if i not in folded]
            pot = sum(contrib); to_call = max(rbet) - rbet[x]
            if x == s and len(live) == 2 and street == 3 and hn in kept and len(b1) == 5 and len(b2) == 5:
                c1, c2 = cls(kept[hn], b1), cls(kept[hn], b2); lo, hi = min(c1, c2), max(c1, c2); B = band(lo, hi)
                if to_call > 0 and pending is None:
                    fr = to_call / max(1, pot - to_call)
                    key = (B, size(fr))
                    if k == "call":
                        share = wins.get(s, 0) / total_win
                        calls[key][0] += 1; calls[key][1] += (share * (pot + to_call) - to_call) / bb
                        calls[key][2] += share > 0
                    elif k == "fold": folds[key] += 1
                    pending = True
                elif to_call == 0 and pending is None:
                    pending = True
                    share = wins.get(s, 0) / total_win
                    opp_fold = any(ev.get("kind") == "fold" and ev.get("seat") != s for ev in h["events"][h["events"].index(e):])
                    if k == "raise":
                        ev_bb = (pot if opp_fold else share * (pot + 2 * (a - rbet[s])) - (a - rbet[s])) / bb
                        rb[B][0] += 1; rb[B][1] += ev_bb
                    elif k == "check":
                        rest = h["events"][h["events"].index(e) + 1:]
                        if not any(ev.get("kind") == "raise" for ev in rest):
                            rc[B][0] += 1; rc[B][1] += share * pot / bb
            if street == 0 and k == "raise": pfa = x
            if street == 1 and x == s and pfa == s and len(live) == 2 and flop_first and to_call == 0:
                flop_first = False
                if k == "raise":
                    fr = (a - rbet[s]) / max(1, pot)
                    rest = h["events"][h["events"].index(e) + 1:]
                    resp = next((ev for ev in rest if ev.get("seat") not in (s, None) and ev["kind"] in ("fold", "call", "raise")), None)
                    if resp: cb[size(fr)][0] += 1; cb[size(fr)][1] += resp["kind"] == "fold"
            if street == 1 and x != s and k in ("raise",): flop_first = False if x is not None and pfa == s and False else flop_first
            if k == "fold": folded.add(x)
            if k == "call": contrib[x] += a; rbet[x] += a
            if k == "raise": contrib[x] += a - rbet[x]; rbet[x] = a
print(f"tables={tables}")
print("1) HU river, facing a bet. call EV (bb, realized at showdown) and our call/fold counts:")
for key in sorted(set(calls) | set(folds)):
    n, ev, w = calls.get(key, [0, 0.0, 0])
    print(f"  {key[0]:16} {key[1]:8} calls={n:5d} EV/call={ev/n if n else float('nan'):+7.2f}bb won%={100*w/n if n else 0:5.1f}  folds={folds.get(key,0):5d}")
print("2) HU river, first to act or checked to: bet EV vs check-through EV (bb), by hand band:")
for B in sorted(set(rb) | set(rc)):
    nb, eb = rb.get(B, [0, 0.0]); nc, ec = rc.get(B, [0, 0.0])
    print(f"  {B:16} bet n={nb:5d} EV={eb/nb if nb else float('nan'):+6.2f}bb   check-through n={nc:5d} EV={ec/nc if nc else float('nan'):+6.2f}bb")
print("3) HU flop, we raised preflop and bet first: opponent fold rate vs break-even (bet/(pot+bet)):")
be = {"<1/3": 0.25, "1/3-2/3": 0.37, "2/3-1": 0.47, ">pot": 0.55}
for k, (n, fo) in cb.items(): print(f"  size {k:8} n={n:5d} fold={100*fo/n:5.1f}%  break-even~{100*be[k]:.0f}%")
