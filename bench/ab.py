"""Fast in-process paired A/B: several hero bots play the SAME tables (same seed, same seat, same opponents).

No subprocesses and no 1 ms enforcement, so it is 5-10x faster than `poker-agent play` and machine load cannot
cause timeouts. Dealing is seeded per hand, so the per-table difference between two arms is a paired sample.
Legality is still checked on every hero decision (an illegal action counts as a failure and plays the fallback).

Usage (any cwd; needs the venv with eval7 + the kit's engine):
  python bench/ab.py --arms new=bot/agent.py old=/path/s5/agent.py \
      --opps v1 v1 v3 v3 s4 s4 s4 --root /path/to/bots --tables 1600 --seed ab1 --procs 8 [--json out.json]
  --arms   name=path pairs; the first arm is the reference for paired differences.
  --opps   7 opponents: a directory name under --root (uses <root>/<name>/agent.py) or a path to an agent.py.
  --tables tables per arm.  Hero seat rotates with the table index.
Prints per arm: points per table +/- SE, place %, failed hero decisions; then paired differences vs the first arm.
"""
import argparse, importlib.util, json, math, multiprocessing as mp, os, sys

AGENTS = {}


def load(path):
    path = os.path.abspath(path)
    if path not in AGENTS:
        spec = importlib.util.spec_from_file_location(f"bot_{len(AGENTS)}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        AGENTS[path] = mod.Agent()
    return AGENTS[path]


def resolve(name, root):
    if name.endswith(".py"):
        return os.path.abspath(name)
    return os.path.abspath(os.path.join(root, name, "agent.py"))


def run_chunk(task):
    from poker_engine.table import SitAndGo, TableRules
    from poker_engine.variant import load_variant
    from poker_engine.scoring import table_places, table_points
    from poker_agent_protocol.game import is_legal

    arms, opps, seed, tables = task
    n = 1 + len(opps)
    rules = TableRules(variant="double_board_turn_discard", players=n)
    variant = load_variant(rules.variant)
    opp_agents = [load(p) for p in opps]
    out = []
    for t in tables:
        hero = t % n
        row = [t]
        for _, path in arms:
            me = load(path)
            table = SitAndGo(rules=rules, variant=variant, table_id=f"ab-{t}", seed=f"{seed}:{t}")
            agents = [me if i == hero else opp_agents[(i - hero - 1) % len(opps)] for i in range(n)]
            mem = [b""] * n
            fails = [0] * n
            while (st := table.decision()) is not None:
                s = st.seat
                try:
                    act, m = agents[s].act(st, mem[s])
                    ok = is_legal(act, st.legal_actions)
                except Exception:
                    act, m, ok = None, mem[s], False
                if ok:
                    mem[s] = m
                    ok = table.apply(act)
                else:
                    table.apply(None, answered=False)
                if not ok:
                    fails[s] += 1
            res = table.result(tuple(fails))
            pts = table_points(res, table.payouts)
            row.append((pts[hero], table_places(res)[hero], fails[hero], table.hands_played))
        out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", nargs="+", required=True)
    ap.add_argument("--opps", nargs="+", required=True)
    ap.add_argument("--root", default=".")
    ap.add_argument("--tables", type=int, default=400)
    ap.add_argument("--seed", default="ab")
    ap.add_argument("--procs", type=int, default=max(1, (os.cpu_count() or 4) // 2))
    ap.add_argument("--json")
    a = ap.parse_args()
    arms = [(x.split("=", 1)[0], os.path.abspath(x.split("=", 1)[1])) for x in a.arms]
    opps = [resolve(o, a.root) for o in a.opps]
    for _, p in arms:
        if not os.path.exists(p):
            sys.exit(f"missing {p}")
    for p in opps:
        if not os.path.exists(p):
            sys.exit(f"missing {p}")
    step = max(1, min(25, a.tables // (a.procs * 4) or 1))
    tasks = [(arms, opps, a.seed, list(range(i, min(a.tables, i + step)))) for i in range(0, a.tables, step)]
    with mp.Pool(a.procs) as pool:
        rows = sorted(r for chunk in pool.imap_unordered(run_chunk, tasks) for r in chunk)
    n = len(rows)

    def mean_se(v):
        m = sum(v) / len(v)
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / max(1, len(v) - 1))
        return m, sd / math.sqrt(len(v))

    report = {"tables": n, "seed": a.seed, "opps": a.opps, "arms": {}, "paired_vs_first": {}}
    print(f"tables={n} seed={a.seed} opps={' '.join(a.opps)}")
    for k, (name, _) in enumerate(arms):
        pts = [r[1 + k][0] for r in rows]
        m, se = mean_se(pts)
        places = {}
        for r in rows:
            places[r[1 + k][1]] = places.get(r[1 + k][1], 0) + 1
        fails = sum(r[1 + k][2] for r in rows)
        pl = " ".join(f"{p}:{100 * c / n:.1f}" for p, c in sorted(places.items()))
        print(f"{name:12} pts {m:6.2f} +/- {se:.2f}  places% {pl}  hero_failed={fails}  hands/table {sum(r[1 + k][3] for r in rows) / n:.0f}")
        report["arms"][name] = {"pts": m, "se": se, "places": places, "hero_failed": fails}
    for k in range(1, len(arms)):
        d = [r[1 + k][0] - r[1][0] for r in rows]
        m, se = mean_se(d)
        print(f"paired {arms[k][0]} - {arms[0][0]}: {m:+.2f} +/- {se:.2f} (SE over {n} tables, z={m / se if se else 0:+.1f})")
        report["paired_vs_first"][arms[k][0]] = {"diff": m, "se": se}
    if a.json:
        with open(a.json, "w") as f:
            json.dump(report, f)


if __name__ == "__main__":
    main()
