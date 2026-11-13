"""Fork benchmark: measures only the decisions where CAND differs from BASE.
Tables are played with BASE as hero. At each hero decision we ask CAND; where the action differs,
the table is deep-copied twice, each branch takes its own action and plays to the end of that hand
(hero follows BASE in one branch, CAND in the other; same deck and opponents = common random numbers).
Score = hero's ICM tournament equity (points) at hand end, CAND branch minus BASE branch.
Usage: python bench/fork.py --tables 60 --seed f1 BASE.py CAND.py [--opps ...] [--workers 2]"""
import argparse, copy, importlib.util, math, sys, time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
_cache = {}
def agent(path):
    if path not in _cache:
        name = "f%d" % len(_cache)
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod)
        _cache[path] = mod.Agent()
    return _cache[path]
def opp_path(n):
    p = ROOT / "bench" / n / "agent.py"
    return str(p if p.exists() else ROOT / "starter-kit" / "examples" / n / "agent.py")
def label(st, act):
    street = "pre" if not st.board else {3: "flop", 4: "turn", 5: "river"}.get(len(st.board), "?")
    return f"{street if st.phase == 'betting' else 'discard'}:{act.kind}"
def run(args):
    base_p, cand_p, t, seed, opps = args
    from poker_engine.table import SitAndGo, TableRules
    from poker_engine.variant import load_variant
    from poker_agent_sdk import icm
    rules = TableRules(variant="double_board_turn_discard", players=1 + len(opps))
    table = SitAndGo(rules=rules, variant=load_variant(rules.variant), table_id=f"f{t}", seed=f"{seed}:{t}")
    hero = t % rules.players
    others = iter(opps[(t + i) % len(opps)] for i in range(len(opps)))
    seats = [None if i == hero else agent(opp_path(next(others))) for i in range(rules.players)]
    base, cand = agent(base_p), agent(cand_p)
    mem = [b""] * rules.players; cmem = b""
    out = []  # (label base->cand, delta points)
    def finish(tb, m, hero_agent, hero_mem, hand):
        while (st := tb.decision()) is not None and st.hand_number == hand:
            a_ = hero_agent if st.seat == hero else seats[st.seat]
            mm = hero_mem if st.seat == hero else m[st.seat]
            act, mm2 = a_.act(st, mm)
            if st.seat == hero: hero_mem = mm2
            else: m[st.seat] = mm2
            tb.apply(act)
        stacks = list(tb.stacks)
        return icm(stacks, tb.payouts)[hero] if sum(1 for x in stacks if x > 0) > 1 else (tb.payouts[0] if stacks[hero] > 0 else 0)
    while (st := table.decision()) is not None:
        if st.seat == hero:
            a, m2 = base.act(st, mem[hero]); b, cm2 = cand.act(st, cmem)
            if (a.kind, a.amount, a.cards) != (b.kind, b.amount, b.cards):
                ta, tb_ = copy.deepcopy(table), copy.deepcopy(table)
                ma, mb = list(mem), list(mem)
                ta.apply(a); tb_.apply(b)
                ea = finish(ta, ma, base, m2, st.hand_number)
                eb = finish(tb_, mb, cand, cm2, st.hand_number)
                out.append((f"{label(st, a)}->{b.kind}", eb - ea))
            mem[hero], cmem = m2, cm2
            table.apply(a)
        else:
            act, mem[st.seat] = seats[st.seat].act(st, mem[st.seat]); table.apply(act)
    return t, out
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("base"); ap.add_argument("cand")
    ap.add_argument("--tables", type=int, default=60); ap.add_argument("--seed", default="f1")
    ap.add_argument("--opps", default="v1,v2,field,field,field,maniac,maniac"); ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args(); opps = a.opps.split(",")
    bp, cp = str(Path(a.base).resolve()), str(Path(a.cand).resolve())
    t0 = time.time(); per = defaultdict(list); per_table = []
    with Pool(a.workers) as p:
        for t, out in p.imap_unordered(run, [(bp, cp, t, a.seed, opps) for t in range(a.tables)]):
            per_table.append(sum(d for _, d in out))
            for k, d in out: per[k].append(d)
    allv = [d for v in per.values() for d in v]
    def ci(v):
        if len(v) < 2: return 0.0
        m = sum(v) / len(v); return 1.96 * math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1) / len(v))
    print(f"{Path(cp).parent.name} vs {Path(bp).parent.name}: {a.tables} tables, seed={a.seed}, {time.time()-t0:.0f}s")
    print(f"  changed decisions: {len(allv)} ({len(allv)/a.tables:.1f}/table); "
          f"ICM pts per changed decision {sum(allv)/max(1,len(allv)):+.3f} +/- {ci(allv):.3f}; "
          f"per table {sum(per_table)/a.tables:+.3f} +/- {ci(per_table):.3f}")
    for k, v in sorted(per.items(), key=lambda kv: -len(kv[1])):
        print(f"  {k:28} n={len(v):5d} mean={sum(v)/len(v):+.3f} +/- {ci(v):.3f}  per table {sum(v)/a.tables:+.3f}")
