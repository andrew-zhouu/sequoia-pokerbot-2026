"""S009 = Aaryaman's latest bot (origin/compute 362979f, bench/s010/agent.py) + ONE change:
preflop all-in decisions use tournament equity (ICM on every remaining stack) instead of a flat
bubble multiplier. Calls of shoves tighten by the measured ICM risk premium; first-in shoves widen
against players for whom calling is costly and tighten when busting is costly for us."""
import os
b = os.path.expanduser("~/work/bench/")
s = open(b + "s010/agent.py").read()
eng = '''

# ---------------------------------------------------------------- S009: tournament equity (ICM)

S009_CHOP = 0.6  # Two boards chop often: an all-in loses everything less often than in hold'em.


def _icm_one(stacks, i, pay):
    """Malmuth-Harville tournament equity of seat index i, first three places only."""
    T = float(sum(stacks))
    si = stacks[i]
    if si <= 0 or T <= 0:
        return 0.0
    p1 = pay[0] if pay else 0.0
    p2 = pay[1] if len(pay) > 1 else 0.0
    p3 = pay[2] if len(pay) > 2 else 0.0
    eq = p1 * si / T
    n = len(stacks)
    for j in range(n):
        sj = stacks[j]
        if j == i or sj <= 0:
            continue
        pj = sj / T
        tj = T - sj
        if tj <= 0:
            continue
        eq += p2 * pj * si / tj
        if p3:
            for k in range(n):
                sk = stacks[k]
                if k == i or k == j or sk <= 0:
                    continue
                tk = tj - sk
                if tk > 0:
                    eq += p3 * pj * (sk / tj) * si / tk
    return eq


def _s009_stacks(state):
    live = [x for x in state.seats if x.status != "busted"]
    return live, [x.stack + x.bet for x in live]


def _s009_bf(stacks, i, j, pay):
    """Bubble factor of seat i in an all-in against seat j: equity lost when losing / gained when winning."""
    e = min(stacks[i], stacks[j])
    if e <= 0:
        return 1.0
    now = _icm_one(stacks, i, pay)
    w = list(stacks); w[i] += e; w[j] -= e
    l = list(stacks); l[i] -= e; l[j] += e
    gain = _icm_one(w, i, pay) - now
    loss = now - _icm_one(l, i, pay)
    if gain <= 1e-9:
        return 3.0
    return max(0.5, min(3.0, loss / gain))


def s009_call_factor(state, shover_seat):
    """Scale for the range that calls an all-in: 1.0 when tournament equity agrees with chips (heads-up),
    lower when losing the call costs more equity than winning it gains."""
    try:
        live, stacks = _s009_stacks(state)
        if len(live) <= 2:
            return 1.0
        pay = [float(p) for p in state.config.payouts]
        i = next(k for k, x in enumerate(live) if x.seat == state.seat)
        j = next(k for k, x in enumerate(live) if x.seat == shover_seat)
        bf = _s009_bf(stacks, i, j, pay)
        prem = (bf - 1.0) * S009_CHOP
        return max(0.45, min(1.1, 1.0 - 0.45 * prem))
    except Exception:
        return 1.0


def s009_shove_factor(state, waiting):
    """Scale for the first-in shoving range: wider when the players left to act lose a lot of tournament
    equity by calling and losing (they should fold more), tighter when busting is costly for us.
    Near the hand cap chips convert straight to payout equity, so survival is worth more."""
    try:
        live, stacks = _s009_stacks(state)
        if len(live) <= 2 or not waiting:
            return 1.0
        pay = [float(p) for p in state.config.payouts]
        i = next(k for k, x in enumerate(live) if x.seat == state.seat)
        idx = [k for k, x in enumerate(live) if x.seat in waiting]
        idx.sort(key=lambda k: -stacks[k])
        idx = idx[:3]
        if not idx:
            return 1.0
        bf_opp = sum(_s009_bf(stacks, k, i, pay) for k in idx) / len(idx)
        bf_us = _s009_bf(stacks, i, idx[0], pay)  # Against the biggest stack still to act.
        f = 1.0 + 0.30 * (bf_opp - 1.0) - 0.30 * S009_CHOP * (bf_us - 1.0)
        left = state.config.hand_cap - state.hand_number
        if left <= 8 and bf_us > 1.2:
            f = min(f, 1.0) * 0.8
        return max(0.75, min(1.5, f))
    except Exception:
        return 1.0
'''
anchor = "\n\ndef safe_default(state):"
assert s.count(anchor) == 1
s = s.replace(anchor, eng.rstrip() + "\n" + anchor)
old = '''        if state.players_remaining == len(state.config.payouts) + 1:
            shortest = min(s.stack + s.bet for s in state.seats if s.status != "busted")
            if mine > shortest:  # Money bubble: let the short stack bust first.
                defend *= 0.75
'''
assert s.count(old) == 1
s = s.replace(old, "        defend *= s009_call_factor(state, last)  # S009: ICM risk premium replaces the flat bubble x0.75.\n")
old = "                frac *= max(0.6, min(1.3, PRIOR_CALLJAM / max(0.05, cj)))\n"
assert s.count(old) == 1
s = s.replace(old, old + "                frac *= s009_shove_factor(state, waiting)  # S009: tournament-equity pressure.\n")
open(b + "s011/agent.py", "w").write(s); print("S011 built")
