"""Baseline bot for Pittsburgh: double-board hold'em, three hole cards, one discard before the river.

Lightweight and deterministic: no Monte Carlo. Hand strength on each board is a heuristic
"win probability vs one opponent" built from eval7's hand category, how the hole cards
improve on the board, and draws. The discard enumerates every river card for each of the
three two-card holdings on both boards (~250 evaluations, well under 1 ms).
"""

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


def decide_preflop(state):
    """Ranges as hand percentiles: wider with fewer players left to act, better pot odds and
    shorter stacks; push or fold at 15 big blinds or less."""
    bb = max(1, state.blinds.big_blind)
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
        if eff_bb <= 15:
            if pct >= 1 - min(0.95, frac * (1 + (15 - eff_bb) / 12)):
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
    raisers = len({e.seat for e in state.history if e.kind == "raise"})
    defend = (0.12 + 1.1 * odds) / (1 + 0.15 * k) / (1 + 0.5 * max(0, raisers - 1))
    if to_call >= 0.5 * mine:  # Calling commits us: pure pot odds, Pittsburgh runs close.
        defend = 0.06 + 1.0 * odds
    defend = min(0.85, defend)
    reraise = defend * 0.3
    if pct >= 1 - reraise:
        if eff_bb <= 25 or to_call >= 0.3 * mine:
            return jam()
        return raise_to(state, high_bet * 3) or call_or_check(state)
    if pct >= 1 - defend:
        return call_or_check(state)
    return fold_or_check(state)


def decide_postflop(state):
    boards = [list(b) for b in state.variant.get("boards") or [state.board, state.board]]
    opponents = sum(1 for s in state.seats if s.seat != state.seat and s.status in ("active", "all_in"))
    e1 = postflop_strength(state.cards, boards)
    eq = e1 ** (1 + 0.65 * max(0, opponents - 1))
    my = me(state)
    pot = state.pot
    to_call = state.to_call
    high_bet = max(s.bet for s in state.seats)
    if to_call == 0:
        if eq >= 0.62 or (eq >= 0.45 and opponents == 1):
            size = 0.75 if eq >= 0.8 else 0.55
            return raise_to(state, high_bet + max(state.blinds.big_blind, int(pot * size))) or Action.check()
        return Action.check()
    odds = to_call / (pot + to_call)
    if eq >= (0.75 if opponents == 1 else 0.82) and state.can("raise"):
        return raise_to(state, high_bet + max(to_call, int((pot + to_call) * 0.8))) or Action.call()
    if eq >= odds + 0.04 or (eq >= odds and to_call <= state.blinds.big_blind):
        return Action.call()
    if to_call >= my.stack and eq >= odds - 0.02:
        return Action.call()
    return fold_or_check(state)


def safe_default(state):
    if state.phase == "discard":
        return Action("discard", cards=(0,))
    return fold_or_check(state)


def decide(state):
    if state.phase == "discard":
        boards = [list(b) for b in state.variant["boards"]]
        return Action("discard", cards=(choose_discard(list(state.cards), boards),))
    if state.phase != "betting":  # Unknown phase: the variant's automatic choice.
        first = state.legal_actions[0]
        return Action(first.kind, first.min_amount)
    if not state.board:
        return decide_preflop(state)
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
            action = decide(state)
            if action is None or not legal(state, action):
                action = safe_default(state)
        except Exception:
            action = safe_default(state)
        return action, b""
