"""Our preflop at 3-6 players: forced vs avoidable losses, and fold-to-raise by position,
raise size, effective stack, opener looseness. Streams the file twice (opener rates first).
Usage: python bench/preflop_audit.py data/hands-<id>.jsonl.gz [max_tables]"""
import gzip, json, sys
from collections import Counter, defaultdict
path = sys.argv[1]; limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9

def tables():
    with gzip.open(path, "rt") as f:
        f.readline(); n = 0
        while n < limit:
            pub = f.readline()
            if not pub: return
            t = json.loads(pub); me = json.loads(f.readline())["you"]; n += 1
            yield t, me

def pre(h):
    out = []
    for e in h["events"]:
        if e["kind"] == "board": break
        out.append(e)
    return out

# Pass 1: per-entry open rate (raise when first in) at 3-6 players.
chances, opens = Counter(), Counter()
for t, me in tables():
    for h in t["hands"]:
        alive = sum(1 for x in h["stacks_before"] if x > 0)
        if not 3 <= alive <= 6: continue
        raised = False; seen = set()
        for e in pre(h):
            if e["kind"] not in ("fold", "check", "call", "raise") or e.get("seat") is None: continue
            s = e["seat"]
            if s not in seen and not raised:
                chances[t["seats"][s]] += 1; opens[t["seats"][s]] += e["kind"] == "raise"
            seen.add(s); raised |= e["kind"] == "raise"
rate = {k: opens[k] / chances[k] for k in chances if chances[k] >= 50}
def otype(entry):
    r = rate.get(entry)
    return "?" if r is None else "tight<20%" if r < 0.2 else "mid20-40%" if r < 0.4 else "loose>40%"

# Pass 2: our seat.
net = Counter(); n_tables = 0
fold = defaultdict(Counter)
steal = Counter()
for t, me in tables():
    s = me["seat"]
    if t["fillers"][s]: continue
    n_tables += 1
    for h in t["hands"]:
        sb_ = h["stacks_before"]
        if sb_[s] == 0: continue
        alive = sum(1 for x in sb_ if x > 0)
        if not 3 <= alive <= 6: continue
        ev = pre(h); bb = h["blinds"][1]
        reached_flop = any(e["kind"] == "board" for e in h["events"])
        blinds = [e["seat"] for e in ev if e["kind"] == "blind"]
        pos = "SB" if blinds[:1] == [s] else "BB" if blinds[1:2] == [s] else "BTN" if h["button"] == s else "other"
        my_actions = [e for e in ev if e.get("seat") == s and e["kind"] in ("fold", "check", "call", "raise")]
        voluntary = any(e["kind"] in ("call", "raise") for e in my_actions)
        d = (h["stacks_after"][s] - sb_[s]) / bb
        if not reached_flop:
            net["forced_fold" if not voluntary else ("vol_win" if d > 0 else "vol_loss")] += d
        # Facing exactly one raise on our first decision.
        first = None; raises_before = []
        for e in ev:
            if e.get("seat") == s and e["kind"] in ("fold", "check", "call", "raise"):
                first = e; break
            if e["kind"] == "raise": raises_before.append(e)
        if first is not None and len(raises_before) == 1:
            r = raises_before[0]
            size = r.get("amount", 0) / bb
            allin = r.get("amount", 0) >= sb_[r["seat"]]
            sz = "allin" if allin else "<=2.5x" if size <= 2.5 else "2.5-4x" if size <= 4 else ">4x"
            eff = min(sb_[s], sb_[r["seat"]]) / bb
            ef = "<=10" if eff <= 10 else "10-20" if eff <= 20 else ">20"
            ot = otype(t["seats"][r["seat"]])
            for key in (("pos", pos), ("size", sz), ("eff", ef), ("opener", ot)):
                c = fold[key]; c["n"] += 1; c["fold"] += first["kind"] == "fold"
        # Steal chances: no raise or call before us, on BTN/SB.
        if first is not None and pos in ("BTN", "SB") and not any(e["kind"] in ("raise", "call") for e in ev[:ev.index(first)]):
            steal[pos + "_n"] += 1; steal[pos + "_open"] += first["kind"] == "raise"
            if first["kind"] == "raise" and not reached_flop: steal[pos + "_won"] += 1
print(f"tables={n_tables}  (3-6 players alive only)")
print("Preflop-ended hands, net BB per table:")
for k in ("forced_fold", "vol_loss", "vol_win"): print(f"  {k:12} {net[k]/n_tables:+7.2f}")
print("Fold rate on first decision vs a single raise:")
for key in sorted(fold): c = fold[key]; print(f"  {key[0]:6} {key[1]:10} n={c['n']:6d} fold={100*c['fold']/c['n']:5.1f}%")
for p in ("BTN", "SB"):
    n = steal[p + "_n"]; o = steal[p + "_open"]
    print(f"Steal chance {p}: n={n} opened={100*o/max(1,n):.1f}%  won preflop when opened={100*steal[p+'_won']/max(1,o):.1f}%")
