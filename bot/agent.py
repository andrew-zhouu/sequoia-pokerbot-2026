"""Baseline bot for Pittsburgh: double-board hold'em, three hole cards, one discard before the river.

Lightweight and deterministic: no Monte Carlo. Hand strength on each board is a heuristic
"win probability vs one opponent" built from eval7's hand category, how the hole cards
improve on the board, and draws. The discard enumerates every river card for each of the
three two-card holdings on both boards (~250 evaluations, well under 1 ms).
"""

import json
from bisect import bisect_left

import eval7
import poker_agent_sdk
from poker_agent_sdk import Action, GameState

RANKS = "23456789TJQKA"
RANK = {r: i + 2 for i, r in enumerate(RANKS)}
CARD = {r + s: eval7.Card(r + s) for r in RANKS for s in "cdhs"}
ALL = tuple(CARD)
PAIRS = ((0, 1), (0, 2), (1, 2))

# Warm eval7 at import.
eval7.evaluate([CARD["As"], CARD["Kd"], CARD["Qh"], CARD["Jc"], CARD["9s"]])


# ---------------------------------------------------------------- hand values

def _straight_draw(ranks):
    """2 for an open-ended draw (4 consecutive), 1 for a gutshot, else 0."""
    s = set(ranks)
    if 14 in s:
        s.add(1)
    best = 0
    for lo in range(1, 11):
        n = sum((lo + k) in s for k in range(5))
        if n == 4:
            if all((lo + k) in s for k in range(4)) or all((lo + k) in s for k in range(1, 5)):
                best = max(best, 2 if 1 < lo < 10 or lo + 4 in s else 1)
            else:
                best = max(best, 1)
    return best


def made_value(hole, board):
    """Heuristic win chance vs one opponent with `hole` (2 card strings) on `board` now."""
    bobj = [CARD[c] for c in board]
    bcat = eval7.evaluate(bobj) >> 24
    return _made([CARD[c] for c in hole], sorted((RANK[c[0]] for c in hole), reverse=True),
                 bobj, bcat, sorted((RANK[c[0]] for c in board), reverse=True))


def _made(hobj, hr, bobj, bcat, br):
    """made_value on pre-converted cards: hobj/bobj eval7 cards, hr/br ranks high to low,
    bcat the board's own category."""
    cat = eval7.evaluate(hobj + bobj) >> 24
    if cat == 0:
        return 0.08 + 0.10 * (hr[0] - 2) / 12
    if cat <= bcat and cat <= 2:  # Only the board's own pair(s).
        return 0.12 + 0.10 * (hr[0] - 2) / 12
    if cat == 1:
        pocket = hr[0] == hr[1]
        if pocket:
            if hr[0] > br[0]:
                return 0.72 + 0.1 * (hr[0] - 2) / 12
            return 0.42 if hr[0] > br[min(1, len(br) - 1)] else 0.32
        prank = next(r for r in hr if r in br)
        kicker = hr[0] if hr[1] == prank else hr[1]
        if prank == br[0]:
            return 0.56 + 0.12 * (kicker - 2) / 12
        if len(br) > 1 and prank == br[1]:
            return 0.44
        return 0.34
    if cat == 2:
        return 0.55 if bcat == 1 else 0.78
    if cat == 3:
        return 0.30 if bcat == 3 else 0.86
    if cat == 4:
        return 0.90
    if cat == 5:
        return 0.93 if bcat < 5 else 0.6 + 0.3 * (hr[0] - 2) / 12
    if cat == 6:
        return 0.96 if bcat < 6 else 0.5
    return 0.99


def board_value(hole, board):
    """made_value plus draw equity while cards are still to come (flop/turn)."""
    v = made_value(hole, board)
    left = 5 - len(board)
    if left <= 0:
        return v
    cards = list(hole) + list(board)
    suits = [c[1] for c in cards]
    draw = 0.0
    for s in "cdhs":
        if suits.count(s) == 4 and any(c[1] == s for c in hole) and [c[1] for c in board].count(s) < 4:
            draw = max(draw, 0.18 if left == 2 else 0.09)
    sd = _straight_draw([RANK[c[0]] for c in cards])
    if sd and v < 0.9:
        draw = max(draw, (0.16 if sd == 2 else 0.08) * (1.0 if left == 2 else 0.55))
    return min(0.99, v + draw * (1 - v))


def postflop_strength(cards, boards):
    """Pot share vs one opponent: the best holding (pre-discard: any two of three)."""
    holds = [(cards[i], cards[j]) for i, j in PAIRS] if len(cards) == 3 else [tuple(cards)]
    return max((board_value(h, boards[0]) + board_value(h, boards[1])) / 2 for h in holds)


def choose_discard(cards, boards):
    """Index of the card to throw away: the kept pair with the best expected value over
    every river card on both boards."""
    dead = set(cards) | set(boards[0]) | set(boards[1])
    if len(boards[0]) >= 5:
        rivers = [None]
    else:  # Each board gets its own river card; a card seen on either board can't come.
        rivers = [c for c in ALL if c not in dead]
    holds = []
    for i, j in PAIRS:
        h = (cards[i], cards[j])
        holds.append(([CARD[h[0]], CARD[h[1]]], sorted((RANK[c[0]] for c in h), reverse=True)))
    totals = [0.0, 0.0, 0.0]
    for board in boards:
        base = [CARD[c] for c in board]
        base_r = [RANK[c[0]] for c in board]
        for r in rivers:
            if r is None:
                bobj, br = base, sorted(base_r, reverse=True)
            else:
                bobj, br = base + [CARD[r]], sorted(base_r + [RANK[r[0]]], reverse=True)
            bcat = eval7.evaluate(bobj) >> 24
            for k, (hobj, hr) in enumerate(holds):
                totals[k] += _made(hobj, hr, bobj, bcat, br)
    k = max(range(3), key=totals.__getitem__)
    i, j = PAIRS[k]
    return 3 - i - j


# ---------------------------------------------------------------- preflop

def chen(a, b):
    ra, rb = sorted((RANK[a[0]], RANK[b[0]]), reverse=True)
    pts = {14: 10, 13: 8, 12: 7, 11: 6}.get(ra, ra / 2)
    if ra == rb:
        return max(5, pts * 2)
    if a[1] == b[1]:
        pts += 2
    gap = ra - rb - 1
    pts -= (0, 1, 2, 4)[gap] if gap < 3 else 5
    if gap <= 1 and ra < 12:
        pts += 1
    return pts


def preflop_score(cards):
    """Best two-card Chen score plus a bonus for what the third card adds."""
    scores = sorted((chen(cards[i], cards[j]) for i, j in PAIRS), reverse=True)
    return scores[0] + 0.25 * scores[1] + 0.1 * scores[2]


def _score_table():
    import random
    rng = random.Random(7)
    return sorted(preflop_score(rng.sample(ALL, 3)) for _ in range(20000))


SCORES = _score_table()


def percentile(cards):
    """Fraction of random three-card hands this hand beats preflop (0..1)."""
    from bisect import bisect_left
    return bisect_left(SCORES, preflop_score(cards)) / len(SCORES)


# Fraction of hands to open when folded to us, by players still to act behind us.
OPEN = {0: 1.0, 1: 0.72, 2: 0.50, 3: 0.38, 4: 0.30, 5: 0.24, 6: 0.19, 7: 0.15, 8: 0.13, 9: 0.12}


def behind(state):
    """Opponents still in the hand who have not acted voluntarily yet this hand."""
    acted = {e.seat for e in state.history if e.kind in ("fold", "check", "call", "raise")}
    return sum(1 for s in state.seats
               if s.seat != state.seat and s.status == "active" and s.seat not in acted)


def position(state):
    """0.0 = first to act preflop, 1.0 = button."""
    live = [s.seat for s in state.seats if s.status != "busted"]
    n = len(live)
    if n <= 2:
        return 1.0
    order = sorted(live, key=lambda s: (s - state.button - 1) % len(state.seats))
    i = order.index(state.seat)  # 0 = SB, 1 = BB, ..., n-1 = button
    return ((i - 2) % n) / (n - 1)


# ---------------------------------------------------------------- opponent tracking
#
# Per-seat preflop counts, kept in `memory` and updated from `state.events`, blended with
# priors measured on the real field (practice round 13b7f112, 2,500 tables).
# Stats list per seat: [unopened_chances, opens, faced_3bet, folded_to_3bet,
#                       first_actions, shoves, faced_shove, called_shove]

PRIOR_OPEN = {"5+": 0.25, "3-4": 0.40, "HU": 0.58}
PRIOR_SHOVE = {"5+": 0.03, "3-4": 0.12, "HU": 0.24}
PRIOR_F3 = 0.61
PRIOR_CALLJAM = 0.27
PRIOR_W = 8.0

# Shove-or-fold below these effective stacks (BB); above them, normal small raises.
JAM_LATE = 10
JAM_EARLY = 10


def bucket(state):
    n = sum(1 for s in state.seats if s.status != "busted")
    return "HU" if n <= 2 else "3-4" if n <= 4 else "5+"


def rate(num, den, prior):
    return (num + PRIOR_W * prior) / (den + PRIOR_W)


def load_memory(memory, state):
    try:
        m = json.loads(memory) if memory else {}
        if not isinstance(m, dict) or not isinstance(m.get("s", {}), dict):
            m = {}
    except Exception:  # Cut or corrupt memory: start over.
        m = {}
    m.setdefault("s", {})
    m.setdefault("k", {})  # Last known stack per seat (from `stack` events).
    m.setdefault("p", None)  # Parse state of the hand in progress.
    try:
        update_stats(m, state)
    except Exception:
        m["p"] = None
    return m


def update_stats(m, state):
    stats, stacks, p = m["s"], m["k"], m["p"]
    start = state.config.starting_stack
    for e in state.events:
        kind = e.kind
        if kind == "hand":
            p = {"pre": 1, "r": [], "a": [], "j": None, "cj": [], "f3": 0}
        elif kind == "stack" and e.seat is not None:
            stacks[str(e.seat)] = e.amount
        elif p and p["pre"]:
            if kind == "board":
                p["pre"] = 0
            elif kind in ("fold", "check", "call", "raise") and e.seat is not None:
                s = str(e.seat)
                st = stats.setdefault(s, [0] * 8)
                if s not in p["a"]:
                    p["a"].append(s)
                    st[4] += 1
                    if not p["r"]:
                        st[0] += 1
                        st[1] += kind == "raise"
                if len(p["r"]) >= 2 and s == p["r"][0] and not p["f3"]:
                    p["f3"] = 1
                    st[2] += 1
                    st[3] += kind == "fold"
                if p["j"] is not None and s != p["j"] and s not in p["cj"]:
                    p["cj"].append(s)
                    st[6] += 1
                    st[7] += kind in ("call", "raise")
                if kind == "raise":
                    if p["j"] is None and e.amount >= 0.97 * stacks.get(s, start):
                        p["j"] = s
                        st[5] += 1
                    p["r"].append(s)
    m["p"] = p


def seat_stat(m, seat):
    return m["s"].get(str(seat), [0] * 8)


# ---------------------------------------------------------------- actions

def raise_to(state, total):
    r = state.can("raise")
    if not r:
        return None
    return Action.raise_to(int(max(r.min_amount, min(r.max_amount, total))))


def call_or_check(state):
    return Action.check() if state.can("check") else Action.call()


def fold_or_check(state):
    return Action.check() if state.can("check") else Action.fold()


def me(state):
    return next(s for s in state.seats if s.seat == state.seat)


def decide_preflop(state, m):
    """Ranges as hand percentiles: wider with fewer players left to act, better pot odds and
    shorter stacks; push or fold when short. Calling and 3-betting ranges follow the
    raiser's observed tendencies (field priors until we have data)."""
    bb = max(1, state.blinds.big_blind)
    bk = bucket(state)
    my = me(state)
    mine = my.stack + my.bet
    others = [s.stack + s.bet for s in state.seats
              if s.seat != state.seat and s.status in ("active", "all_in")]
    eff_bb = min(mine, max(others, default=mine)) / bb
    pct = percentile(state.cards)
    k = behind(state)
    high_bet = max(s.bet for s in state.seats)
    to_call = state.to_call
    jam = lambda: raise_to(state, mine) or call_or_check(state)

    if high_bet <= bb:  # Unopened, or limped.
        limpers = sum(1 for e in state.history if e.kind == "call")
        frac = OPEN.get(k, 0.12) * (0.8 ** max(0, limpers))
        jam_zone = JAM_LATE if k <= 2 else JAM_EARLY  # Field calls ~20-30% of 8-25 BB shoves.
        if eff_bb <= jam_zone:
            # Tighten against players behind who call shoves often, widen against folders.
            acted = {e.seat for e in state.history if e.kind in ("fold", "check", "call", "raise")}
            waiting = [s.seat for s in state.seats if s.seat != state.seat
                       and s.status == "active" and s.seat not in acted]
            if waiting:
                cj = sum(rate(seat_stat(m, s)[7], seat_stat(m, s)[6], PRIOR_CALLJAM)
                         for s in waiting) / len(waiting)
                frac *= max(0.6, min(1.3, PRIOR_CALLJAM / max(0.05, cj)))
            if pct >= 1 - min(0.95, frac * (1 + (jam_zone - eff_bb) / 12)):
                return jam()
        elif pct >= 1 - frac:
            size = 2.2 if len(others) <= 1 else 2.5
            return raise_to(state, int(bb * (size + max(0, limpers)))) or call_or_check(state)
        if state.can("check"):
            return Action.check()
        if to_call <= bb // 2 + 1 and pct >= 1 - min(0.9, frac * 1.6):  # Complete the SB.
            return Action.call()
        return Action.fold()

    # Facing a raise (or a shove).
    odds = to_call / (state.pot + to_call)
    raise_seats = [e.seat for e in state.history if e.kind == "raise"]
    raisers = len(set(raise_seats))
    opener, last = raise_seats[0], raise_seats[-1]
    so, sl = seat_stat(m, opener), seat_stat(m, last)
    open_rate = rate(so[1], so[0], PRIOR_OPEN[bk])
    defend = (0.12 + 1.1 * odds) / (1 + 0.15 * k) / (1 + 0.5 * max(0, raisers - 1))
    defend = min(defend, max(0.12, 1.4 * open_rate))  # Don't over-defend vs tight openers.
    committed = to_call >= 0.5 * mine
    shover = next((s for s in state.seats if s.seat == last), None)
    if committed or (shover is not None and shover.status == "all_in"):
        # Call a shove with roughly the top of the shover's own range, scaled by odds.
        shove_rate = rate(sl[5], sl[4], PRIOR_SHOVE[bk])
        width = max(shove_rate, open_rate if raisers == 1 and not committed else 0)
        defend = min(0.85, max(width * (0.6 + 1.2 * odds), 2 * odds - 0.8))
        if state.players_remaining == len(state.config.payouts) + 1:
            shortest = min(s.stack + s.bet for s in state.seats if s.status != "busted")
            if mine > shortest:  # Money bubble: let the short stack bust first.
                defend *= 0.75
        reraise = defend * 0.4
    else:
        reraise = defend * 0.3
        if raisers == 1:
            f3 = rate(so[3], so[2], PRIOR_F3)
            if f3 >= 0.6 and k <= 2:  # Opener folds to 3-bets: 3-bet more, scaled by looseness.
                reraise += (f3 - 0.55) * 0.8 * min(1.0, open_rate / 0.3)
            elif f3 < 0.45:  # Sticky opener: 3-bet for value only, flat more.
                reraise = defend * 0.2
        reraise = min(reraise, defend)
    if pct >= 1 - reraise:
        if eff_bb <= 25 or to_call >= 0.3 * mine:
            return jam()
        return raise_to(state, high_bet * 3) or call_or_check(state)
    if pct >= 1 - defend:
        return call_or_check(state)
    return fold_or_check(state)

def decide_preflop_v1(state):
    bb = max(1, state.blinds.big_blind)
    my = me(state)
    stack_bb = (my.stack + my.bet) / bb
    score = preflop_score(state.cards)
    pos = position(state)
    high_bet = max(s.bet for s in state.seats)
    facing_raise = high_bet > bb
    to_call = state.to_call
    open_th = 13.5 - 3.0 * pos  # Three cards: everyone is stronger, so tighter than hold'em.
    if stack_bb <= 12:  # Push or fold.
        jam_th = (12.5 if facing_raise else 10.5 - 2.5 * pos) - (12 - stack_bb) * 0.25
        if score >= jam_th:
            return raise_to(state, my.stack + my.bet) or call_or_check(state)
        return fold_or_check(state)
    if not facing_raise:
        if score >= open_th:
            limpers = sum(1 for s in state.seats if s.bet == bb and s.seat != state.seat)
            return raise_to(state, bb * (2.5 + limpers)) or call_or_check(state)
        if state.can("check"):
            return Action.check()
        if score >= open_th - 2 and to_call <= bb // 2 + 1:  # Complete the small blind.
            return Action.call()
        return Action.fold()
    raise_bb = high_bet / bb
    if score >= 19.5 or (score >= 17 and raise_bb <= 4):
        if stack_bb <= 30:
            return raise_to(state, my.stack + my.bet) or call_or_check(state)
        return raise_to(state, high_bet * 3) or call_or_check(state)
    odds = to_call / (state.pot + to_call)
    call_th = 15.5 - 2 * pos + 4 * odds + (0 if raise_bb <= 4 else 2)
    if score >= call_th and to_call <= 0.25 * (my.stack + my.bet):
        return call_or_check(state)
    return fold_or_check(state)




# ---------------------------------------------------------------- calibrated pot share (v4)
#
# Fitted offline (equity/gen.py + equity/fit.py) against a Monte Carlo reference for this
# variant: both boards from one deck, opponents dealt three cards from a range and
# discarding after the turn, the pot split per board. Key per (street, opponents, range):
# coefficients for [1, e1, emin, e1^2], where e1 is the best pair's mean board value and
# emin its weaker board. Range 0.4 = opponents' typical postflop range, 0.15 = a betting range.
EQ_COEF = {"3,1,0.4": [0.1335, 0.8673, -0.0563, -0.0842], "3,1,0.15": [0.092, 0.6673, -0.0619, 0.1967], "3,2,0.4": [0.0847, 0.4694, -0.2133, 0.4502], "3,2,0.15": [0.1394, 0.0676, -0.3769, 0.95], "3,3,0.4": [0.0904, 0.1646, -0.2515, 0.7439], "3,3,0.15": [0.1341, -0.0638, -0.4124, 1.0144], "4,1,0.4": [-0.0627, 1.206, 0.1112, -0.3361], "4,1,0.15": [-0.0239, 0.7759, -0.1402, 0.3266], "4,2,0.4": [0.0537, 0.1938, -0.2413, 0.9466], "4,2,0.15": [0.1405, -0.3147, -0.4251, 1.6292], "4,3,0.4": [0.0676, 0.0325, -0.4478, 1.1707], "4,3,0.15": [0.1876, -0.6181, -0.4107, 1.7291], "5,1,0.4": [-0.1686, 1.2871, 0.0035, -0.2564], "5,1,0.15": [-0.0091, 0.4245, -0.4449, 1.0004], "5,2,0.4": [0.017, 0.1651, -0.5344, 1.1646], "5,2,0.15": [0.112, -0.3694, -0.628, 1.8264], "5,3,0.4": [0.0885, -0.2996, -0.5838, 1.5586], "5,3,0.15": [0.126, -0.5549, -0.5999, 1.8774]}


def strength_feats(cards, boards):
    holds = [(cards[i], cards[j]) for i, j in PAIRS] if len(cards) == 3 else [tuple(cards)]
    best_v = None
    for h in holds:
        v1, v2 = board_value(h, boards[0]), board_value(h, boards[1])
        if best_v is None or v1 + v2 > best_v[0] + best_v[1]:
            best_v = (v1, v2)
    return (best_v[0] + best_v[1]) / 2, min(best_v)


def pot_share(cards, boards, nopp, bet_frac):
    """Calibrated expected pot share vs `nopp` opponents. `bet_frac` (0..1) moves the
    opponents' range from typical (0) toward a strong betting range (1)."""
    street = min(5, max(3, len(boards[0])))
    n = min(3, max(1, nopp))
    e1, emin = strength_feats(cards, boards)
    x = (1.0, e1, emin, e1 * e1)
    def model(rg):
        c = EQ_COEF[f"{street},{n},{rg}"]
        return min(0.99, max(0.0, sum(a * b for a, b in zip(c, x))))
    eq = model("0.4") * (1 - bet_frac) + model("0.15") * bet_frac
    if nopp > 3:  # Beyond the table: scale by fair share.
        eq *= 4 / (nopp + 1)
    return eq


def decide_postflop(state):
    boards = [list(b) for b in state.variant.get("boards") or [state.board, state.board]]
    opponents = sum(1 for s in state.seats if s.seat != state.seat and s.status in ("active", "all_in"))
    n = max(1, opponents)
    my = me(state)
    pot = state.pot
    to_call = state.to_call
    high_bet = max(s.bet for s in state.seats)
    fair = 1.0 / (n + 1)
    if to_call == 0:
        eq = pot_share(state.cards, boards, n, 0.0)
        if eq >= (0.58 if n == 1 else 1.35 * fair):
            size = 0.75 if eq >= (0.72 if n == 1 else 1.8 * fair) else 0.55
            return raise_to(state, high_bet + max(state.blinds.big_blind, int(pot * size))) or Action.check()
        return Action.check()
    # Facing a bet: the bigger it is relative to the pot, the stronger the bettor's range.
    bet_frac = min(1.0, to_call / max(1, 0.6 * (pot - to_call)))
    eq = pot_share(state.cards, boards, n, bet_frac)
    odds = to_call / (pot + to_call)
    margin = 0.02 + 0.03 * (n - 1)
    all_in_call = to_call >= my.stack
    if all_in_call:
        margin += 0.02
        if state.players_remaining == len(state.config.payouts) + 1:
            shortest = min(s.stack + s.bet for s in state.seats if s.status != "busted")
            if my.stack + my.bet > shortest:  # Money bubble: need a clearer edge.
                margin += 0.04
    if eq >= (0.70 if n == 1 else 2.0 * fair) and state.can("raise"):
        return raise_to(state, high_bet + max(to_call, int((pot + to_call) * 0.8))) or Action.call()
    if eq >= odds + margin:
        return Action.call()
    return fold_or_check(state)


# ---------------------------------------------------------------- v5 targeted preflop spots
# At 3-6 players, use the range-based logic only in two spots; v1 everywhere else.
V5_STEAL = True   # Unopened, no limpers, button or small blind (<= 2 players behind).
V5_DEFEND = False  # Big blind facing one small raise (<= 3 BB) that doesn't commit us.


def v5_spot(state):
    alive = sum(1 for s in state.seats if s.status != "busted")
    if not 3 <= alive <= 6:
        return False
    bb = max(1, state.blinds.big_blind)
    high = max(s.bet for s in state.seats)
    hist = state.history
    if V5_STEAL and high <= bb and not any(e.kind == "call" for e in hist) and 1 <= behind(state) <= 2:
        return True
    if V5_DEFEND and sum(1 for e in hist if e.kind == "raise") == 1:
        mine = me(state)
        is_bb = any(e.kind == "blind" and e.seat == state.seat and e.amount >= bb for e in hist)
        if is_bb and high <= 3 * bb and state.to_call < 0.3 * (mine.stack + mine.bet):
            return True
    return False


def safe_default(state):
    if state.phase == "discard":
        return Action("discard", cards=(0,))
    return fold_or_check(state)


def decide(state, m):
    if state.phase == "discard":
        boards = [list(b) for b in state.variant["boards"]]
        return Action("discard", cards=(choose_discard(list(state.cards), boards),))
    if state.phase != "betting":  # Unknown phase: the variant's automatic choice.
        first = state.legal_actions[0]
        return Action(first.kind, first.min_amount)
    if not state.board:
        if bucket(state) == "HU" or v5_spot(state):
            return decide_preflop(state, m)
        return decide_preflop_v1(state)  # Elsewhere: v1's proven tight ranges.
    return decide_postflop(state)


def legal(state, action):
    for la in state.legal_actions:
        if la.kind == action.kind:
            if action.kind == "raise":
                return la.min_amount <= action.amount <= la.max_amount
            if action.kind == "discard":
                return len(action.cards) == 1 and 0 <= action.cards[0] < len(state.cards)
            return True
    return False


class Agent(poker_agent_sdk.Agent):
    def act(self, state: GameState, memory: bytes) -> tuple[Action, bytes]:
        try:
            m = load_memory(memory, state)
        except Exception:
            m = {"s": {}, "k": {}, "p": None}
        try:
            action = decide(state, m)
            if action is None or not legal(state, action):
                action = safe_default(state)
        except Exception:
            action = safe_default(state)
        try:
            out = json.dumps(m, separators=(",", ":")).encode()
            if len(out) > 16000:
                out = b""
        except Exception:
            out = b""
        return action, out
