

# ---------------------------------------------------------------- S007: range-aware pot share
#
# Turn and river decisions from an exact double-board evaluation against a sampled opponent
# range, instead of fixed made-hand scores. Opponents are dealt three cards from the real unseen
# deck (our cards, our discard and both boards removed), keep their best pair, and are narrowed
# by their line on this street. Pot share = half per board (ties split); multiway approximated
# as the per-board win probability to the power of the number of opponents. Any failure falls
# back to the S006 path.

import random as _random

_CI = {c: i for i, c in enumerate(ALL)}
_EV = eval7.evaluate
S007_K_RIVER = 60
S007_K_TURN = 22
S007_R_TURN = 4


def _s007_seed(cards, boards):
    v = 7
    for c in list(cards) + list(boards[0]) + list(boards[1]):
        v = (v * 53 + _CI[c] + 1) & 0x7FFFFFFF
    return v


def _pct(vals):
    n = len(vals)
    order = sorted(range(n), key=vals.__getitem__)
    out = [0.0] * n
    for k, i in enumerate(order):
        out[i] = (k + 0.5) / n
    return out


def _opp_sample(rng, deck, B1, B2, K):
    """K opponent holdings: three cards dealt, the pair with the best rank sum kept.
    Returns [(cards, r1, r2)]."""
    opp = []
    for _ in range(K):
        x = rng.sample(deck, 3)
        best = None
        for i, j in PAIRS:
            p = [CARD[x[i]], CARD[x[j]]]
            r1 = _EV(p + B1)
            r2 = _EV(p + B2)
            if best is None or r1 + r2 > best[1] + best[2]:
                best = ((x[i], x[j]), r1, r2)
        opp.append(best)
    return opp


def _window(opp, lo, hi):
    """Opponent holdings between strength quantiles lo..hi (0 weakest, 1 strongest)."""
    K = len(opp)
    p1 = _pct([o[1] for o in opp])
    p2 = _pct([o[2] for o in opp])
    order = sorted(range(K), key=lambda i: p1[i] + p2[i])
    a = min(K - 1, int(lo * K))
    b = max(a + 1, int(hi * K))
    return [opp[i] for i in order[a:b]]


def s007_share(cards, boards, dead_extra, n_opp, lo, hi):
    """Expected pot share of our best holding vs n_opp opponents from the lo..hi range window."""
    b1, b2 = list(boards[0]), list(boards[1])
    dead = set(cards) | set(b1) | set(b2) | set(dead_extra)
    deck = [c for c in ALL if c not in dead]
    rng = _random.Random(_s007_seed(cards, boards))
    B1 = [CARD[c] for c in b1]
    B2 = [CARD[c] for c in b2]
    n = max(1, n_opp)
    if len(b1) >= 5:  # River: two cards each, all known boards.
        sel = _window(_opp_sample(rng, deck, B1, B2, S007_K_RIVER), lo, hi)
        h = [CARD[c] for c in cards[:2]]
        h1, h2 = _EV(h + B1), _EV(h + B2)
        w1 = w2 = 0.0
        for _, r1, r2 in sel:
            w1 += 1.0 if h1 > r1 else 0.5 if h1 == r1 else 0.0
            w2 += 1.0 if h2 > r2 else 0.5 if h2 == r2 else 0.0
        w1 /= len(sel)
        w2 /= len(sel)
        return 0.5 * (w1 ** n + w2 ** n)
    # Turn: we hold three cards and discard before the river; so does everyone.
    sel = _window(_opp_sample(rng, deck, B1, B2, S007_K_TURN), lo, hi)
    used = set()
    for o in sel:
        used.update(o[0])
    rest = [c for c in deck if c not in used]
    holds = [(cards[i], cards[j]) for i, j in PAIRS] if len(cards) == 3 else [tuple(cards[:2])]
    tot = [0.0] * len(holds)
    for _ in range(S007_R_TURN):
        x, y = rng.sample(rest, 2)
        R1 = B1 + [CARD[x]]
        R2 = B2 + [CARD[y]]
        o1 = [_EV([CARD[o[0][0]], CARD[o[0][1]]] + R1) for o in sel]
        o2 = [_EV([CARD[o[0][0]], CARD[o[0][1]]] + R2) for o in sel]
        for k, h in enumerate(holds):
            hh = [CARD[h[0]], CARD[h[1]]]
            h1, h2 = _EV(hh + R1), _EV(hh + R2)
            w1 = sum(1.0 if h1 > r else 0.5 if h1 == r else 0.0 for r in o1) / len(sel)
            w2 = sum(1.0 if h2 > r else 0.5 if h2 == r else 0.0 for r in o2) / len(sel)
            tot[k] += 0.5 * (w1 ** n + w2 ** n)
    return max(tot) / S007_R_TURN  # We choose our discard before the river: best pair on average.


def s007_postflop(state):
    """Turn/river action by expected pot share vs the opponents' line-conditioned range.
    Returns None to defer to the S006 logic."""
    boards = [list(b) for b in state.variant.get("boards") or []]
    if len(boards) != 2 or len(boards[0]) < 4:
        return None
    street = len(boards[0])
    my = me(state)
    n_opp = sum(1 for s in state.seats if s.seat != state.seat and s.status in ("active", "all_in"))
    if n_opp < 1:
        return None
    alive = sum(1 for s in state.seats if s.status != "busted")
    dead = list(state.variant.get("discarded") or [])
    pot = state.pot
    to_call = state.to_call
    bb = max(1, state.blinds.big_blind)
    high_bet = max(s.bet for s in state.seats)
    raises, checked, pfa = street_context(state)
    turn_extra = 0.03 if street == 4 else 0.0  # More betting can follow on the turn.

    if to_call == 0:
        if not state.can("raise"):
            return Action.check()
        # Value: our share against the range that would call a bet (top ~55%; field callers are sticky).
        lo = 0.45 if not checked else 0.40
        share = s007_share(state.cards, boards, dead, n_opp, lo, 1.0)
        if share >= 0.58 + turn_extra:
            size = 0.75 if share >= 0.72 else 0.5
            return raise_to(state, high_bet + max(bb, int(pot * size))) or Action.check()
        return Action.check()

    # Facing a bet or raise: the field's turn/river aggression is mostly value.
    bet_frac = to_call / max(1, pot - to_call)
    if raises >= 2:
        lo = 0.85
    else:
        lo = 1.0 - max(0.20, min(0.50, 0.50 - 0.20 * bet_frac))
    share = s007_share(state.cards, boards, dead, n_opp, lo, 1.0)
    odds = to_call / (pot + to_call)
    margin = 0.02 + 0.02 * (n_opp - 1) + turn_extra
    stack_off = to_call >= 0.3 * my.stack
    if stack_off and alive >= 3:
        stacks = sorted(s.stack + s.bet for s in state.seats if s.status != "busted")
        mine = my.stack + my.bet
        bubble = alive == len(state.config.payouts) + 1
        if bubble and mine > stacks[0]:
            margin += 0.06  # Money bubble as a middle/big stack: busting first is very costly.
        elif alive >= 5:
            margin += 0.03  # Early stack-offs: survival still carries value.
        elif mine == stacks[0]:
            margin -= 0.02  # Shortest stack late: we need to gamble to place.
    if share >= 0.72 and state.can("raise") and raises < 2:
        return raise_to(state, high_bet + max(to_call, int((pot + to_call) * 0.8))) or Action.call()
    if share >= odds + margin:
        return Action.call()
    return fold_or_check(state)
