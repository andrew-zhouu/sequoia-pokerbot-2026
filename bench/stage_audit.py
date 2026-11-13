"""Where our tournament points go: preflop-only vs postflop hands (by how they end), bust timing,
and late-stage decisions by chip rank. Uses equity_before/after (ICM points).
Usage: python bench/stage_audit.py data/hands-<id>.jsonl.gz [max_tables]"""
import gzip, json, sys
from collections import Counter, defaultdict
path = sys.argv[1]; limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
f = gzip.open(path, "rt"); f.readline()
pts = defaultdict(float); cnt = Counter(); bust_hand = []; tables = 0; place_pts = Counter()
late = defaultdict(lambda: [0, 0.0])
while tables < limit:
    pub = f.readline()
    if not pub: break
    t = json.loads(pub); me = json.loads(f.readline())["you"]; s = me["seat"]
    if t["fillers"][s]: continue
    tables += 1
    for h in t["hands"]:
        sb = h["stacks_before"]
        if sb[s] == 0: continue
        d = h["equity_after"][s] - h["equity_before"][s]
        alive = sum(1 for x in sb if x > 0)
        ev = h["events"]
        folded_pre = False; saw_flop = False; street = 0; we_bet_post = False; we_called_post = False
        for e in ev:
            if e["kind"] == "board":
                if e.get("amount", 1) == 1: street += 1
                continue
            if e.get("seat") != s: continue
            if street == 0 and e["kind"] == "fold": folded_pre = True
            if street >= 1:
                saw_flop = True
                if e["kind"] == "raise": we_bet_post = True
                if e["kind"] == "call": we_called_post = True
        showdown = any(e["kind"] == "show" and e.get("seat") == s for e in ev)
        post = [e for e in ev if e.get("seat") == s and e["kind"] in ("check", "call", "raise", "fold")]
        st_ = 0; post = []
        for e in ev:
            if e["kind"] == "board":
                if e.get("amount", 1) == 1: st_ += 1
                continue
            if st_ >= 1 and e.get("seat") == s and e["kind"] in ("check", "call", "raise", "fold"): post.append(e["kind"])
        if street >= 1 and not folded_pre: saw_flop = True
        if not saw_flop: key = "preflop-only"
        elif showdown and not post: key = "all-in before the flop (runout)"
        elif showdown and "raise" in post: key = "postflop showdown, we bet"
        elif showdown and "call" in post: key = "postflop showdown, called down"
        elif showdown: key = "postflop showdown, checked down"
        elif "fold" in post: key = "postflop, we folded"
        else: key = "postflop, won without showdown"
        pts[key] += d; cnt[key] += 1
        if 3 <= alive <= 5:
            stacks = sorted((x for x in sb if x > 0), reverse=True)
            rank = stacks.index(sb[s]) + 1
            r = "leader" if rank == 1 else "shortest" if rank == alive else "middle"
            late[(alive, r)][0] += 1; late[(alive, r)][1] += d
        if h["stacks_after"][s] == 0: bust_hand.append(h.get("hand", 0) or (t["hands"].index(h) + 1))
print(f"tables={tables}")
print("Points per table by hand type (ICM equity change, includes blinds):")
for k in sorted(pts, key=lambda k: pts[k]): print(f"  {k:36} n={cnt[k]:7d} pts/table={pts[k]/tables:+7.3f} per hand={pts[k]/cnt[k]:+.4f}")
b = sorted(bust_hand)
print(f"Busts: {len(b)}; bust by hand 40: {100*sum(1 for x in b if x <= 40)/tables:.1f}% of tables; by hand 80: {100*sum(1 for x in b if x <= 80)/tables:.1f}%; median bust hand {b[len(b)//2] if b else None}")
print("Late stage (3-5 alive) by our chip rank: hands, pts/table, pts per hand")
for k in sorted(late): n, d = late[k]; print(f"  alive={k[0]} {k[1]:8} n={n:6d} pts/table={d/tables:+.3f} per hand={d/n:+.4f}")
