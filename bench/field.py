"""Field tendencies from a downloaded round (preflop): steal success, response to 3-bets,
calls vs shoves by depth, per-team fold-to-3bet, and our own shove results.
Usage: python bench/field.py data/hands-<id>.jsonl.gz [max_tables]"""
import gzip, json, sys
from collections import Counter, defaultdict

path = sys.argv[1]; limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
f = gzip.open(path, "rt"); header = json.loads(f.readline())
steal = defaultdict(Counter); vs3 = Counter(); team3 = defaultdict(Counter)
vsjam = defaultdict(Counter); ourjam = defaultdict(lambda: [0, 0.0]); open_by = defaultdict(Counter)
tables = 0
def depth(x): return "<=8" if x <= 8 else "8-15" if x <= 15 else "15-25" if x <= 25 else ">25"
while tables < limit:
    pub = f.readline()
    if not pub: break
    t = json.loads(pub); me = json.loads(f.readline())["you"]; tables += 1
    ent = t["seats"]; my = me["seat"]
    for h in t["hands"]:
        sb = h["stacks_before"]; bb = h["blinds"][1]; alive = sum(1 for x in sb if x > 0)
        pc = "HU" if alive == 2 else "3-4" if alive <= 4 else "5+"
        pre = []
        for e in h["events"]:
            if e["kind"] == "board": break
            if e["kind"] in ("fold", "check", "call", "raise"): pre.append(e)
        raises = [i for i, e in enumerate(pre) if e["kind"] == "raise"]
        if not raises: continue
        o = raises[0]; opener = pre[o]["seat"]
        # players yet to act behind the opener = distinct seats acting after o that hadn't acted before
        acted_before = {e["seat"] for e in pre[:o]}
        behind = len({e["seat"] for e in pre[o+1:]} - acted_before - {opener})
        is_jam = pre[o].get("amount", 0) >= sb[opener]
        if opener != my:
            open_by[pc]["opens"] += 1
        # steal success: everyone after the open folds
        after = pre[o+1:]
        key = (pc, min(behind, 3))
        if opener != my:
            steal[key]["n"] += 1; steal[key]["won"] += all(e["kind"] == "fold" for e in after)
        # response to a 3-bet by the opener
        if len(raises) >= 2:
            r3 = raises[1]; three = pre[r3]["seat"]
            resp = next((e for e in pre[r3+1:] if e["seat"] == opener), None)
            if resp and opener != my:
                vs3["n"] += 1; vs3[resp["kind"]] += 1
                tm = ent[opener]; team3[tm]["n"] += 1; team3[tm]["fold"] += resp["kind"] == "fold"
        # calls vs a preflop shove (first raise that is all-in), by jammer depth
        for i in raises:
            e = pre[i]
            if e.get("amount", 0) >= sb[e["seat"]]:
                d = depth(sb[e["seat"]] / bb)
                responders = [x for x in pre[i+1:] if x["seat"] != e["seat"]]
                if e["seat"] != my and responders:
                    vsjam[(pc, d)]["n"] += 1; vsjam[(pc, d)]["called"] += any(x["kind"] in ("call", "raise") for x in responders)
                if e["seat"] == my:
                    k = (pc, d); ourjam[k][0] += 1
                    ourjam[k][1] += (h["stacks_after"][my] - sb[my]) / bb
                break
print(f"tables analyzed: {tables}")
print("\nSteal success (opener not us): P(all fold) by players-left, players behind opener")
for k in sorted(steal): c = steal[k]; print(f"  {k}: n={c['n']:6d} all-fold={100*c['won']/c['n']:5.1f}%")
print(f"\nOpener facing a 3-bet: n={vs3['n']}  fold={100*vs3['fold']/max(1,vs3['n']):.1f}%  call={100*vs3['call']/max(1,vs3['n']):.1f}%  4bet={100*vs3['raise']/max(1,vs3['n']):.1f}%")
rows = sorted(((100*c['fold']/c['n'], c['n'], tm) for tm, c in team3.items() if c['n'] >= 40))
print(f"  per-team fold-to-3bet (teams with >=40 samples: {len(rows)}): min={rows[0][0]:.0f}% p25={rows[len(rows)//4][0]:.0f}% median={rows[len(rows)//2][0]:.0f}% p75={rows[3*len(rows)//4][0]:.0f}% max={rows[-1][0]:.0f}%" if rows else "  too few per-team samples")
print("\nField calling a preflop shove, by players-left and shover depth (BB)")
for k in sorted(vsjam): c = vsjam[k]; print(f"  {k}: n={c['n']:6d} called={100*c['called']/c['n']:5.1f}%")
print("\nOur (v1) preflop shoves: count and avg net BB per shove")
for k in sorted(ourjam): n, s = ourjam[k]; print(f"  {k}: n={n:5d} avg_net={s/n:+6.2f} BB")
