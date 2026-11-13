"""In-process latency benchmark: real engine tables, our bot timed directly on every call.
Usage (from starter-kit): .venv/bin/python ../bench/latency.py [tables] [seed] [opponent ...]"""
import importlib.util, statistics, sys, time
from pathlib import Path
from poker_engine.table import SitAndGo, TableRules
from poker_engine.variant import load_variant
from poker_agent_protocol.game import is_legal

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m); return m.Agent()

root = Path('/Users/aaryaman/Desktop/Dev/sequoia-pokerbot-2026')
tables = int(sys.argv[1]) if len(sys.argv) > 1 else 20
seed = sys.argv[2] if len(sys.argv) > 2 else "lat"
opps = sys.argv[3:] or ["check_or_fold"] * 4 + ["min_raiser"] * 3
import os
ours = load(Path(os.environ.get("BOT", root / "bot/agent.py")), "ours")
others = {n: load(root / "bench" / n / "agent.py" if (root / "bench" / n).is_dir() else root / f"starter-kit/examples/{n}/agent.py", n) for n in set(opps)}
rules = TableRules(variant="double_board_turn_discard", players=1 + len(opps))
variant = load_variant(rules.variant)
times = {}; illegal = 0
for t in range(tables):
    table = SitAndGo(rules=rules, variant=variant, table_id=f"lat-{t}", seed=f"{seed}:{t}")
    hero = t % rules.players
    agents = [others[opps[(i - hero - 1) % len(opps)]] if i != hero else ours for i in range(rules.players)]
    mem = [b""] * rules.players
    while (st := table.decision()) is not None:
        a = agents[st.seat]
        t0 = time.thread_time_ns(); act, m = a.act(st, mem[st.seat]); dt = time.thread_time_ns() - t0
        if a is ours:
            key = st.phase if st.phase != "betting" else ("preflop" if not st.board else f"board{len(st.board)}")
            times.setdefault(key, []).append(dt)
            illegal += not is_legal(act, st.legal_actions)
        mem[st.seat] = m
        table.apply(act)
allt = sorted(x for v in times.values() for x in v)
q = lambda v, p: v[min(len(v) - 1, int(p * len(v)))] / 1000
print(f"decisions={len(allt)} illegal={illegal}")
print(f"{'phase':9} {'n':>6} {'mean_us':>8} {'p50':>7} {'p99':>7} {'max':>7}")
for k, v in sorted(times.items()) + [("ALL", allt)]:
    v = sorted(v); print(f"{k:9} {len(v):6d} {statistics.mean(v)/1000:8.1f} {q(v,.5):7.1f} {q(v,.99):7.1f} {v[-1]/1000:7.1f}")
