"""Baseline bot for Pittsburgh: double-board hold'em, three hole cards, one discard before the river.

Lightweight and deterministic: no Monte Carlo. Hand strength on each board is a heuristic
"win probability vs one opponent" built from eval7's hand category, how the hole cards
improve on the board, and draws. The discard enumerates every river card for each of the
three two-card holdings on both boards (~250 evaluations, well under 1 ms).
"""

import os

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMBA_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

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
    """(pot share vs one opponent, better-board value, worse-board value) of the best holding
    (pre-discard: any two of three)."""
    holds = [(cards[i], cards[j]) for i, j in PAIRS] if len(cards) == 3 else [tuple(cards)]
    best = (-1.0, 0.0, 0.0)
    for h in holds:
        a, b = board_value(h, boards[0]), board_value(h, boards[1])
        if (a + b) / 2 > best[0]:
            best = ((a + b) / 2, max(a, b), min(a, b))
    return best


def choose_discard(cards, boards):
    """Index of the card to throw away: the kept pair with the best expected value over
    every river card on both boards."""
    dead = set(cards) | set(boards[0]) | set(boards[1])
    if len(boards[0]) >= 5:
        rivers = [None]
    else:  # Each board gets its own river card; a card seen on either board can't come.
        rivers = [c for c in ALL if c not in dead][::2]  # Every other river: halves the hot path, same ranking.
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
JAM_LATE = 15
JAM_EARLY = 15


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
    alive = sum(1 for s in state.seats if s.status != "busted")
    high_bet = max(s.bet for s in state.seats)
    to_call = state.to_call
    jam = lambda: raise_to(state, mine) or call_or_check(state)

    if high_bet <= bb:  # Unopened, or limped.
        limpers = sum(1 for e in state.history if e.kind == "call")
        frac = OPEN.get(k, 0.12) * (0.8 ** max(0, limpers))
        if alive >= 5 and eff_bb >= 25 and k >= 3:
            # Deep and 5+ handed (S004): the tight S001 made +2.1 pts/table here, the loose S002/S003 lost 1.2-1.5.
            # S005: these opens earned +0.5 to +0.8 bb each in round 6 at S004's 0.6 / 0.75, which already matched the
            # top-15 teams' frequencies (30/20/16/12% with 3/4/5/6 behind): widen only slightly.
            frac *= 0.66 if alive >= 7 else 0.82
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
                frac *= s009_shove_factor(state, waiting)  # S009: tournament-equity pressure.
            if pct >= 1 - min(0.95, frac * (1 + (jam_zone - eff_bb) / 12)):
                return jam()
        elif pct >= 1 - frac:
            size = 3.0 if k == 1 and alive > 2 else 2.2  # SB vs BB: the BB folds 68% to 3x, 58% to 2.5x.
            return raise_to(state, int(bb * (size + max(0, limpers)))) or call_or_check(state)
        if state.can("check"):
            return Action.check()
        return Action.fold()  # Never limp: open-limping is the strongest marker of losing bots (rho -0.65).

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
        # S004: field jams are strong. Top teams call 38% under 8bb, 15-17% at 8bb+; we called 32-43% and bled.
        # S005 (round 6, bb per call): 6-10bb +1.16, 10-15bb +1.79, 15-20bb +0.78, 20-25bb +0.13, 25-40bb -0.47, 40bb+ -2.77.
        risk_bb = min(to_call, my.stack) / bb
        if bk == "HU":  # No ICM heads-up: chip EV.
            cap = 0.50 if risk_bb < 8 else 0.26 if risk_bb < 25 else 0.10 if risk_bb < 40 else 0.04
        else:
            cap = (0.40 if risk_bb < 8 else 0.20 if risk_bb < 12 else 0.18 if risk_bb < 15 else 0.16 if risk_bb < 25
                   else 0.05 if risk_bb < 40 else 0.025)
            if risk_bb < 6:
                defend = max(defend, 0.38)  # Top-15 teams call 42% of shoves under 6 bb; we called 27% for +0.58 bb each.
        if state.seat in raise_seats and risk_bb < 25 and shover is not None and shover.status == "all_in":
            # We opened and got re-shoved: S004 folded 85% of these, and the 15% it called earned +2.5 to +3.3 bb.
            # Call by price instead (hands that beat a top-15% re-shoving range often enough).
            cap = 0.10 if odds > 0.42 else 0.16 if odds > 0.38 else 0.24 if odds > 0.34 else 0.35
            defend = max(defend, cap)
        defend = min(defend, cap)
        defend *= s009_call_factor(state, last)  # S009: ICM risk premium replaces the flat bubble x0.75.
        reraise = defend * 0.4
    else:
        reraise = defend * 0.3
        if raisers == 1:
            f3 = rate(so[3], so[2], PRIOR_F3)
            if f3 >= 0.6 and k <= 2:  # Opener folds to 3-bets: 3-bet more, scaled by looseness.
                reraise += (f3 - 0.55) * 0.8 * min(1.0, open_rate / 0.3)
            elif f3 < 0.45:  # Sticky opener: 3-bet for value only, flat more.
                reraise = defend * 0.2
        if raisers == 1 and eff_bb <= 25:
            reraise *= 1.4  # S005: re-shoves earned +1.6 to +2.3 bb each at 6-25 bb; top-15 teams re-raise 23%, we 15%.
        if raisers == 1 and my.bet >= bb and bk != "HU":
            # S005: our big-blind 3-bets earned +1.6 to +2.2 bb at a 17-18% frequency; the top 20 teams 3-bet 25-35%.
            reraise = max(reraise, 0.26 if alive <= 4 else 0.20)
            defend = max(defend, reraise)
        reraise = min(reraise, defend)
        if bk == "HU":  # Winners 3-bet 37% and fold only 45% heads-up; we folded 63%.
            defend = max(defend, 0.55)
            reraise = max(reraise, 0.30)
        if raisers >= 2 and eff_bb >= 40:
            reraise = min(reraise, 0.025)  # S005: deep preflop stack-offs lost 6.4-8.3 bb each in round 6.
    if pct >= 1 - reraise:
        if eff_bb <= 25 or to_call >= 0.3 * mine:
            return jam()
        return raise_to(state, high_bet * 3) or call_or_check(state)
    # S004: cold-calling a raise lost 1.6-2.3 bb per hand from every seat at 5+ handed (even the BB, vs 1 bb
    # for folding) and 0.4-0.7 at 3-4 handed. Flat only when facing a shove, heads-up, or in the BB short-handed.
    shove_call = committed or (shover is not None and shover.status == "all_in")
    # S005: big-blind calls cost 0.41 bb (ours, 3-4 handed) and 0.56 bb (top-20 teams, 5+ handed) against 1 bb for a
    # fold, so the big blind may also call a single small open at any table size when nobody else has called.
    bb_call = (my.bet >= bb and raisers == 1 and to_call <= 1.7 * bb
               and not any(e.kind == "call" for e in state.history))
    can_flat = shove_call or alive <= 2 or (alive <= 4 and my.bet >= bb) or bb_call
    if pct >= 1 - defend and can_flat:
        return call_or_check(state)
    return fold_or_check(state)


def street_context(state):
    """(raises on the current street, an opponent checked this street, last preflop raiser's seat)."""
    raises, checked, pfa, pre = 0, False, None, True
    for e in state.history:
        k = e.kind
        if k == "board":
            if e.amount == 1:
                pre, raises, checked = False, 0, False
        elif k == "raise":
            raises += 1
            if pre:
                pfa = e.seat
        elif k == "check" and e.seat != state.seat:
            checked = True
    return raises, checked, pfa


def decide_postflop(state):
    """S004 postflop. Field facts (4 practice rounds): two pair is the median winning hand on a board; a hand
    strong on one board and weak on the other loses at showdown; turn/river bets are value (shown bluffs 1-3%)
    and callers are sticky, so no bluffs after the flop, thin big value bets, and real folds to pressure."""
    boards = [list(b) for b in state.variant.get("boards") or [state.board, state.board]]
    opponents = sum(1 for s in state.seats if s.seat != state.seat and s.status in ("active", "all_in"))
    alive = sum(1 for s in state.seats if s.status != "busted")
    e1, hi, lo = postflop_strength(state.cards, boards)
    eq = e1 ** (1 + 0.65 * max(0, opponents - 1))
    my = me(state)
    pot = state.pot
    to_call = state.to_call
    bb = max(1, state.blinds.big_blind)
    high_bet = max(s.bet for s in state.seats)
    street = len(boards[0])  # 3 flop, 4 turn, 5 river
    strong2 = hi >= 0.78 and lo >= 0.44  # Two pair+ on one board and a real pair on the other.
    monster = hi >= 0.90 and lo >= 0.56  # Straight+ on one board, top pair+ on the other.
    raises, checked, pfa = street_context(state)
    if to_call == 0:
        if not state.can("raise"):
            return Action.check()
        size = 0.0
        if street == 3:
            if eq >= 0.62 or (eq >= 0.45 and opponents == 1):
                size = 0.75 if eq >= 0.8 else 0.66
            elif opponents == 1 and (pfa == state.seat or checked) and int(pot * 0.7) <= 0.15 * my.stack:
                size = 0.7  # Heads-up flop stab: the field folds 43-53% to 0.6-1.0 pot (break-even 40-50%).
        elif monster or eq >= 0.8:
            size = 0.9  # River callers continue 54% vs a pot-size bet: size value up.
        elif strong2 or eq >= (0.66 if opponents == 1 else 0.72):
            size = 0.6
        elif opponents == 1 and checked and ((hi >= 0.56 and lo >= 0.44) or (hi >= 0.86 and lo >= 0.32)):
            # S005 thin value after a check: top-15 teams bet 51% of turns and 42% of rivers when checked to, we 23-25%.
            # A pair or better on both boards with top pair+ on one, or trips+ with a pair on the other.
            size = 0.5
        if size:
            return raise_to(state, high_bet + max(bb, int(pot * size))) or Action.check()
        return Action.check()
    odds = to_call / (pot + to_call)
    bet_frac = to_call / max(1, pot - to_call)
    if state.can("raise") and (monster or (eq >= (0.80 if opponents == 1 else 0.86) and lo >= 0.44)):
        return raise_to(state, high_bet + max(to_call, int((pot + to_call) * 0.8))) or Action.call()
    committing = to_call >= 0.35 * my.stack
    if raises >= 2 or (committing and alive >= 5 and odds > 0.25):
        # A postflop raise from this field is value (6-7% raise, 1% check-raise); early stack-offs need both boards.
        ok = monster or eq >= 0.80 or (strong2 and odds <= 0.25)
    elif street == 5 and (s8 := s008_river(state, boards, opponents, bet_frac)) is not None:
        # S008: scoop-aware river call. Needs the price plus a margin (more multiway and when committing).
        ok = s8 >= odds + 0.03 + 0.02 * (opponents - 1) + (0.03 if committing else 0.0)
    elif street == 5:
        if bet_frac >= 0.66:  # Callers of 2/3 pot+ lose with two pair and worse; trips is break-even.
            ok = hi >= 0.90 or (hi >= 0.86 and lo >= 0.44) or (strong2 and odds <= 0.22)
        elif bet_frac >= 0.33:
            ok = hi >= 0.56 and eq >= odds + 0.05  # S005: our river fold was 50% against 42% for the top 15.
        else:
            ok = hi >= 0.56 or eq >= odds + 0.04
    elif street == 4:
        ok = eq >= odds + 0.10
    else:
        ok = eq >= odds + 0.06 or (eq >= odds and to_call <= bb)
    if not ok and to_call >= my.stack and odds <= 0.25 and eq >= odds + 0.05:
        ok = True  # Short all-in call at a good price.
    return Action.call() if ok else fold_or_check(state)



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
S007_K_RIVER = 48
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


def s008_river(state, boards, opponents, bet_frac):
    """Expected pot share on the river vs the range that bets this size: half the pot per board, so a hand
    that wins both boards (scoop) counts double a hand that wins one. None = use the category rule."""
    try:
        if len(boards) != 2 or len(boards[0]) != 5 or len(boards[1]) != 5 or len(state.cards) != 2:
            return None
        top = max(0.20, min(0.50, 0.50 - 0.20 * bet_frac))  # Bigger bets come from stronger hands.
        dead = list(state.variant.get("discarded") or [])
        return s007_share(list(state.cards), boards, dead, max(1, opponents), 1.0 - top, 1.0)
    except Exception:
        return None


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
        return decide_preflop(state, m)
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
