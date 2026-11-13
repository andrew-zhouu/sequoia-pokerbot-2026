"""Per-team tendencies from a downloaded round (all seats' public actions), streamed.
Usage: python bench/team_profile.py data/hands-<id>.jsonl.gz TEAMS.json [max_tables]"""
import gzip, json, sys
from collections import Counter, defaultdict
path, teams_path = sys.argv[1], sys.argv[2]; limit = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
top = json.load(open(teams_path))
st = defaultdict(Counter)          # team -> counters ("FIELD" aggregates everyone except us)
f = gzip.open(path, "rt"); header = json.loads(f.readline())
team_of = {e["entry_id"]: e["team_name"] for e in header["entries"]}
ACT = ("fold", "check", "call", "raise")
def bk(alive): return "HU" if alive == 2 else "3-4" if alive <= 4 else "5+"
def dp(x): return "<=10" if x <= 10 else "10-20" if x <= 20 else ">20"
n = 0
while n < limit:
    pub = f.readline()
    if not pub: break
    t = json.loads(pub); me = json.loads(f.readline())["you"]; n += 1
    names = [team_of.get(e, "?") for e in t["seats"]]
    for h in t["hands"]:
        sb_ = h["stacks_before"]; bb = h["blinds"][1]; alive = sum(1 for x in sb_ if x > 0); B = bk(alive)
        blinds = [e["seat"] for e in h["events"] if e["kind"] == "blind"]
        def pos(s): return "SB" if blinds[:1] == [s] else "BB" if blinds[1:2] == [s] else "BTN" if h["button"] == s else "other"
        street = 0; raises = []; seen = set(); jam = None; aggressor = None
        flop_bet = False; flop_seen = set(); saw_flop = set()
        for e in h["events"]:
            k = e["kind"]; s = e.get("seat")
            if k == "board":
                if e.get("amount", 1) == 1:
                    street += 1
                    if street == 1:
                        aggressor = raises[-1] if raises else None
                        saw_flop = {i for i in range(len(sb_)) if sb_[i] > 0} - {x["seat"] for x in h["events"] if x["kind"] == "fold"}
                continue
            if k == "show" and s is not None:
                for team in (names[s], "FIELD"):
                    if s != me["seat"]: st[team]["showdowns"] += 1
                continue
            if k not in ACT or s is None or s == me["seat"]: 
                if k == "raise" and street == 0:
                    if jam is None and e.get("amount", 0) >= sb_[s]: jam = s
                    raises.append(s)
                if k == "raise" and street == 1: flop_bet = True
                continue
            T = (names[s], "FIELD")
            if street == 0:
                if s not in seen:
                    seen.add(s)
                    if not raises:
                        for team in T:
                            c = st[team]; c[f"unop|{B}|{pos(s)}"] += 1; c[f"open|{B}|{pos(s)}"] += k == "raise"
                            c["unop_all"] += 1; c["limp_all"] += k == "call"
                            if k == "raise" and e.get("amount", 0) >= sb_[s]: c[f"shove|{dp(sb_[s]/bb)}"] += 1
                            c[f"unopd|{dp(sb_[s]/bb)}"] += 1
                    elif len(raises) == 1 and pos(s) == "BB" and jam is None:
                        for team in T:
                            c = st[team]; c["bbvs1"] += 1; c["bbfold"] += k == "fold"; c["bb3b"] += k == "raise"
                    if jam is not None and jam != s:
                        for team in T: st[team]["vsjam"] += 1; st[team]["calljam"] += k in ("call", "raise")
                if len(raises) >= 2 and raises[0] == s and not st.get(("f3done", id(h), s)):
                    st[("f3done", id(h), s)] = True
                    for team in T: st[team]["vs3b"] += 1; st[team]["f3b"] += k == "fold"
                if k == "raise":
                    if jam is None and e.get("amount", 0) >= sb_[s]: jam = s
                    raises.append(s)
            else:
                for team in T:
                    c = st[team]; c["post_act"] += 1; c["post_aggr"] += k == "raise"; c["post_call"] += k == "call"
                if street == 1 and s not in flop_seen:
                    flop_seen.add(s)
                    if s == aggressor and not flop_bet:
                        for team in T: st[team]["cb_opp"] += 1; st[team]["cb"] += k == "raise"
                    elif flop_bet:
                        for team in T: st[team]["vsbet"] += 1; st[team]["foldbet"] += k == "fold"
                if street == 1 and k == "raise": flop_bet = True
        for s in saw_flop:
            if s != me["seat"]:
                for team in (names[s], "FIELD"): st[team]["sawflop"] += 1
def pct(c, a, b, minn=30): return f"{100*c[a]/c[b]:5.1f}({c[b]})" if c[b] >= minn else "   -  "
print(f"tables={n}  format: pct(sample size)")
cols = [("open 5+ oth", "open|5+|other", "unop|5+|other"), ("open 5+ BTN", "open|5+|BTN", "unop|5+|BTN"),
        ("open 5+ SB", "open|5+|SB", "unop|5+|SB"), ("open 3-4 BTN", "open|3-4|BTN", "unop|3-4|BTN"),
        ("open 3-4 SB", "open|3-4|SB", "unop|3-4|SB"), ("open HU SB", "open|HU|SB", "unop|HU|SB"),
        ("shove<=10", "shove|<=10", "unopd|<=10"), ("shove10-20", "shove|10-20", "unopd|10-20"),
        ("BB fold v1", "bbfold", "bbvs1"), ("BB 3b v1", "bb3b", "bbvs1"), ("fold v3b", "f3b", "vs3b"),
        ("call jam", "calljam", "vsjam"), ("cbet", "cb", "cb_opp"), ("fold flopbet", "foldbet", "vsbet"),
        ("post aggr%", "post_aggr", "post_act"), ("WTSD", "showdowns", "sawflop")]
for team in top + ["FIELD"]:
    c = st[team]
    print(f"\n## {team}")
    print("  " + "  ".join(f"{name}={pct(c, a, b)}" for name, a, b in cols[:6]))
    print("  " + "  ".join(f"{name}={pct(c, a, b)}" for name, a, b in cols[6:11]))
    print("  " + "  ".join(f"{name}={pct(c, a, b)}" for name, a, b in cols[11:]))
