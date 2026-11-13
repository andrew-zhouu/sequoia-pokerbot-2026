"""Build separable S006 variants from the unchanged S004 control (bench/s004/agent.py).
  python bench/build_s006.py OUT_DIR A|B|C|ABC
A: river calls with two-board strength (conservative above pot size)
B: heads-up river value bets with two pair+/straight+ on one board
C: 0.5-pot heads-up flop stabs, only vs opponents who fold to flop bets (per-seat counters)"""
import os, sys
out, groups = sys.argv[1], sys.argv[2]
s = open(os.path.expanduser("~/work/bench/s004/agent.py")).read()
def sub(old, new):
    global s
    assert s.count(old) == 1, ("anchor", old[:70])
    s = s.replace(old, new)

if "C" in groups:  # per-seat flop fold-to-bet counters ([8] faced, [9] folded), memory passed to postflop
    sub('                st = stats.setdefault(s, [0] * 8)\n',
        '                st = stats.setdefault(s, [0] * 10)\n                if len(st) < 10:\n                    st.extend([0] * (10 - len(st)))\n')
    sub('''            p = {"pre": 1, "r": [], "a": [], "j": None, "cj": [], "f3": 0}''',
        '''            p = {"pre": 1, "r": [], "a": [], "j": None, "cj": [], "f3": 0, "fl": 0, "fb": 0, "fr": []}''')
    sub('''        elif p and p["pre"]:
            if kind == "board":
                p["pre"] = 0''',
        '''        elif p and not p["pre"] and kind == "board" and e.amount == 1:
            p["fl"] = p.get("fl", 0) + 1
            p["fb"] = 0
            p["fr"] = []
        elif p and not p["pre"] and p.get("fl") == 1 and kind in ("fold", "call", "raise", "check") and e.seat is not None:
            s = str(e.seat)  # S006C: each seat's first response to a flop bet
            st = stats.setdefault(s, [0] * 10)
            if len(st) < 10:
                st.extend([0] * (10 - len(st)))
            if p.get("fb") and s not in p.get("fr", []) and kind in ("fold", "call", "raise"):
                p["fr"].append(s)
                st[8] += 1
                st[9] += kind == "fold"
            if kind == "raise":
                p["fb"] = 1
        elif p and p["pre"]:
            if kind == "board":
                p["pre"] = 0
                p["fl"] = 1
                p["fb"] = 0
                p["fr"] = []''')
    sub('def seat_stat(m, seat):\n    return m["s"].get(str(seat), [0] * 8)',
        'def seat_stat(m, seat):\n    st = m["s"].get(str(seat), [0] * 10)\n    return st + [0] * (10 - len(st))')
    sub("def decide_postflop(state):", "def decide_postflop(state, m=None):")
    sub("    return decide_postflop(state)\n", "    return decide_postflop(state, m)\n")
    sub('''            elif opponents == 1 and (pfa == state.seat or checked) and int(pot * 0.7) <= 0.15 * my.stack:
                size = 0.7  # Heads-up flop stab: the field folds 43-53% to 0.6-1.0 pot (break-even 40-50%).''',
        '''            elif opponents == 1 and (pfa == state.seat or checked) and int(pot * 0.5) <= 0.15 * my.stack:
                # S006C: 0.5 pot. Observational: S004's round saw 43.2% folds at 1/3-2/3 pot (n=6,964) vs a 37%
                # break-even and 47.9% at 2/3-1 pot vs 47%. Skip opponents who rarely fold to flop bets.
                opp = next((x.seat for x in state.seats if x.seat != state.seat and x.status in ("active", "all_in")), None)
                fold_rate = 0.43
                if m is not None and opp is not None:
                    so = seat_stat(m, opp)
                    fold_rate = rate(so[9], so[8], 0.43)
                if fold_rate >= 0.33:
                    size = 0.5''')

if "B" in groups:
    sub('''        elif strong2 or eq >= (0.66 if opponents == 1 else 0.72):
            size = 0.6''',
        '''        elif strong2 or eq >= (0.66 if opponents == 1 else 0.72):
            size = 0.6
        elif street == 5 and opponents == 1 and hi >= 0.78:
            # S006B (observational): S004 checked two pair / straight+ on one board through 1,519 / 945 times;
            # when it bet these it realized about twice the check-through value.
            size = 0.5''')

if "A" in groups:
    sub('''    elif street == 5:
        if bet_frac >= 0.66:''',
        '''    elif street == 5 and opponents == 1 and (
            (lo >= 0.78 and bet_frac <= 1.05)                      # two pair+ on both boards, up to pot
            or (hi >= 0.90 and lo >= 0.78)                         # straight+ and two pair+: any size
            or (hi >= 0.78 and lo >= 0.56 and bet_frac <= 1.05)    # two pair + top pair, up to pot
            or (hi >= 0.90 and lo >= 0.44 and bet_frac <= 1.05)):  # straight+ with a pair, up to pot
        # S006A: heads-up river calls with two pair+ on both boards won 85-88% at <= pot (n=522). Overbets
        # (n=7 observed) keep S004's rule unless we hold straight+ and two pair+.
        ok = True
    elif street == 5:
        if bet_frac >= 0.66:''')
os.makedirs(out, exist_ok=True)
open(os.path.join(out, "agent.py"), "w").write(s)
print("built", out, groups)
