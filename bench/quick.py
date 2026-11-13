"""Fast paired benchmark: in-process engine tables (no subprocesses), both cores, matched seeds.
Each table t: same seed for every bot under test, hero in seat t % 8, fixed opponent lineup.
Reports mean points, the paired difference vs the baseline with its standard error, illegal
actions, and the hero's max act() time. Official scoring (poker_engine.scoring.table_points).
Usage: python bench/quick.py --tables 120 --seed q1 BASE.py CAND.py [CAND2.py ...]
       [--opps v1,v2,field,field,field,maniac,maniac] [--workers 2]"""
import argparse, importlib.util, math, sys, time
from multiprocessing import Pool
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
_cache = {}
def agent(path):
    if path not in _cache:
        name = "m%d" % len(_cache)
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod)
        _cache[path] = mod.Agent()
    return _cache[path]
def opp_path(n):
    p = ROOT / "bench" / n / "agent.py"
    return str(p if p.exists() else ROOT / "starter-kit" / "examples" / n / "agent.py")
def play(args):
    hero_path, t, seed, opps = args
    from poker_engine.table import SitAndGo, TableRules
    from poker_engine.variant import load_variant
    from poker_engine.scoring import table_points
    from poker_agent_protocol.game import is_legal
    rules = TableRules(variant="double_board_turn_discard", players=1 + len(opps))
    table = SitAndGo(rules=rules, variant=load_variant(rules.variant), table_id=f"q{t}", seed=f"{seed}:{t}")
    hero_seat = t % rules.players
    seats = [None] * rules.players; others = iter(opps[(t + i) % len(opps)] for i in range(len(opps)))
    for i in range(rules.players):
        seats[i] = agent(hero_path) if i == hero_seat else agent(opp_path(next(others)))
    mem = [b""] * rules.players; illegal = 0; slow = 0.0
    while (st := table.decision()) is not None:
        a = seats[st.seat]
        t0 = time.perf_counter(); act, m = a.act(st, mem[st.seat]); dt = time.perf_counter() - t0
        if st.seat == hero_seat:
            slow = max(slow, dt); illegal += not is_legal(act, st.legal_actions) and act.kind != "discard"
        mem[st.seat] = m; table.apply(act)
    res = table.result(tuple([0] * rules.players))
    return hero_path, t, table_points(res, table.payouts)[hero_seat], illegal, slow
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("bots", nargs="+"); ap.add_argument("--tables", type=int, default=120)
    ap.add_argument("--seed", default="q1"); ap.add_argument("--opps", default="v1,v2,field,field,field,maniac,maniac")
    ap.add_argument("--workers", type=int, default=2); a = ap.parse_args()
    opps = a.opps.split(","); bots = [str(Path(b).resolve()) for b in a.bots]
    jobs = [(b, t, a.seed, opps) for t in range(a.tables) for b in bots]
    t0 = time.time(); res = {}
    with Pool(a.workers) as p:
        for b, t, pts, ill, slow in p.imap_unordered(play, jobs, chunksize=2):
            res.setdefault(b, {})[t] = (pts, ill, slow)
    base = bots[0]
    print(f"{a.tables} tables x {len(bots)} bots, seed={a.seed}, opps={a.opps}, {time.time()-t0:.0f}s")
    for b in bots:
        r = res[b]; pts = [r[t][0] for t in range(a.tables)]
        line = f"{Path(b).parent.name:10} mean={sum(pts)/len(pts):6.2f} illegal={sum(x[1] for x in r.values())} max_act={1000*max(x[2] for x in r.values()):.2f}ms"
        if b != base:
            d = [r[t][0] - res[base][t][0] for t in range(a.tables)]; md = sum(d) / len(d)
            sd = math.sqrt(sum((x - md) ** 2 for x in d) / (len(d) - 1)); se = sd / math.sqrt(len(d))
            changed = sum(1 for x in d if x != 0)
            line += f"  diff vs {Path(base).parent.name}: {md:+.2f} +/- {1.96*se:.2f} (95%), tables changed {changed}/{len(d)}"
        print(line)
