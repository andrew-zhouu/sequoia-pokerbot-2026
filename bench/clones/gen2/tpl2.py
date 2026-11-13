# ---------------------------------------------------------------- actions (clone2 profile P)
#
# Every preflop frequency is a table lookup keyed exactly like clones2/measure.py's cells:
#   ab   players alive: A = 5+, 4, 3, H = heads-up        z  effective stack (bb): 0 <6, 1 6-10, 2 10-15, 3 15-25, 4 25-40, 5 40+
#   rz   chips at risk facing a shove (bb): 0 <6, 1 6-10, 2 10-15, 3 15-25, 4 25+
#   seat class: BS = big blind against a small-blind raise (and heads-up), BB, SB, IP = not in a blind
# The hand's percentile is uniform, so "top R of hands" is played R of the time.

def rnd(state, salt):
    """Deterministic pseudo-random in [0,1) from this decision's own data (nothing carried between calls)."""
    key = "%s|%d|%d|%s" % ("".join(state.cards), state.hand_number, state.seat, salt)
    return (zlib.crc32(key.encode()) % 10007) / 10007.0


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


def _ab(alive):
    return "A" if alive >= 5 else "4" if alive == 4 else "3" if alive == 3 else "H"


def _z(eff):
    return 0 if eff < 6 else 1 if eff < 10 else 2 if eff < 15 else 3 if eff < 25 else 4 if eff < 40 else 5


def _pick(tab, key):
    t = P[tab]
    return t.get(key) or t["*"]


def _open_frac(state, acts, ab, bb, mine, sbs, bbs):
    """Fraction of hands this seat made its own first raise with earlier in this hand, rebuilt from the history."""
    seat = state.seat
    before, folded, ncall = set(), set(), 0
    for e in acts:
        if e.seat == seat and e.kind == "raise":
            break
        before.add(e.seat)
        if e.kind == "fold":
            folded.add(e.seat)
        elif e.kind == "call":
            ncall += 1
    if seat in before:  # Limped or called first and raised later: a rare, narrow line.
        return 0.10
    acted = {e.seat for e in acts}
    others = [s for s in state.seats if s.seat != seat and s.status != "busted"]
    eff = min(mine, max((s.stack + s.bet for s in others if s.seat not in folded), default=mine)) / bb
    z = _z(eff)
    if ncall:
        cls = "BB" if seat == bbs else "SB" if seat == sbs else "IP"
        return max(0.01, _pick("vl", "%s|%s|%d" % (cls, ab, z))[0])
    b = sum(1 for s in others if s.seat not in before and not (s.status == "all_in" and s.seat not in acted))
    return max(0.01, _pick("fi", "%s|%d|%d" % (ab, min(b, 5), z))[0])


def decide_preflop(state):
    bb = max(1, state.blinds.big_blind)
    seat = state.seat
    seats = state.seats
    my = me(state)
    mine = my.stack + my.bet
    alive = sum(1 for s in seats if s.status != "busted")
    ab = _ab(alive)
    eff = min(mine, max((s.stack + s.bet for s in seats if s.seat != seat and s.status in ("active", "all_in")),
                        default=mine)) / bb
    z = _z(eff)
    pct = percentile(state.cards)
    acts = [e for e in state.history if e.kind in ("fold", "check", "call", "raise")]
    raises = [e for e in acts if e.kind == "raise"]
    ncall = sum(1 for e in acts if e.kind == "call")
    mine_acts = [e for e in acts if e.seat == seat]
    bl = [(e.amount or 0, e.seat) for e in state.history if e.kind == "blind"]
    bbs = max(bl)[1] if bl else None
    sbs = min(bl)[1] if len(bl) >= 2 else None
    high_bet = max(s.bet for s in seats)
    to_call = state.to_call
    jam = lambda: raise_to(state, mine) or call_or_check(state)

    if not raises:  # Unopened, or limped.
        if ncall == 0:
            R, S, L = _pick("fi", "%s|%d|%d" % (ab, min(behind(state), 5), z))
            size = P["open_size"][ab]
        else:
            cls = "BB" if seat == bbs else "SB" if seat == sbs else "IP"
            R, S, L = _pick("vl", "%s|%s|%d" % (cls, ab, z))
            size = P["open_size"][ab] + ncall
        if pct >= 1 - R:
            if rnd(state, "j") * R < S:
                return jam()
            return raise_to(state, int(bb * size)) or call_or_check(state)
        if state.can("check"):
            return Action.check()
        if pct >= 1 - R - L and state.can("call"):
            return Action.call()
        return Action.fold()

    first, last = raises[0].seat, raises[-1].seat
    shover = next((s for s in seats if s.seat == last), None)
    if seat == bbs:
        cls = "BS" if (first == sbs or alive == 2) else "BB"
    elif seat == sbs:
        cls = "SB"
    else:
        cls = "IP"

    if shover is not None and shover.status == "all_in":  # Facing a shove: call or fold.
        risk = min(to_call, my.stack) / bb
        rz = 0 if risk < 6 else 1 if risk < 10 else 2 if risk < 15 else 3 if risk < 25 else 4
        raised_before = any(e.kind == "raise" for e in mine_acts)
        c = ("OP" if seat == first else "RR" if raised_before else "FL" if mine_acts else
             "CC" if len(raises) >= 2 else "OC" if ncall >= 1 else cls)
        call = _pick("cj", "%s|%s|%d" % (c, ab, rz))
        if c == "OP":  # Opened: continue with the top part of the opening range.
            rf = _open_frac(state, acts, ab, bb, mine, sbs, bbs)
        elif c == "RR":  # Re-raised earlier and got shoved on: the top part of the re-raising range.
            rf = max(0.01, _pick("vo", "%s|%s|%d" % (cls, ab, z))[0])
        elif c == "FL":  # Called earlier (limp or flat): a narrow slice of hands, so the frequency alone is modelled.
            return call_or_check(state) if rnd(state, "cc") < call else fold_or_check(state)
        else:
            rf = 1.0
        return call_or_check(state) if pct >= 1 - rf * call else fold_or_check(state)

    if not mine_acts:  # First action, facing a raise that is not all-in.
        if len(raises) == 1 and ncall == 0:
            R, S, C = _pick("vo", "%s|%s|%d" % (cls, ab, z))
        else:
            R, S, C = _pick("sq", "%s|%s|%d" % ("BB" if cls == "BS" else cls, ab, z))
            if len(raises) >= 2:  # Cold against a raise and a re-raise: only the very top continues, all-in.
                R = S = min(R, 0.04)
                C = 0.0
        if pct >= 1 - R:
            total = int(high_bet * P["rr_mult"])
            if rnd(state, "j") * R < S or total >= 0.6 * mine:
                return jam()
            return raise_to(state, total) or call_or_check(state)
        if pct >= 1 - R - C:
            return call_or_check(state)
        return fold_or_check(state)

    if seat == first and len(raises) == 2:  # Opened and got re-raised (not all-in): continue with the top of the opening range.
        F, Cc, R4 = _pick("f3", "%s|%d" % (ab, z))
        rf = _open_frac(state, acts, ab, bb, mine, sbs, bbs)
        q = (pct - (1 - rf)) / rf
        if q >= 1 - R4:
            return jam()
        if q >= 1 - R4 - Cc:
            return call_or_check(state)
        return fold_or_check(state)

    # Everything else: limped and got raised, re-raised and got raised again, ...
    odds = to_call / (state.pot + to_call) if to_call > 0 else 0.0
    raised_before = any(e.kind == "raise" for e in mine_acts)
    if pct >= (0.94 if raised_before else 0.975):
        return jam()
    if raised_before:
        return call_or_check(state) if (pct >= 0.90 and odds <= 0.35) else fold_or_check(state)
    return call_or_check(state) if (odds <= 0.28 and rnd(state, "lc") < 0.5) else fold_or_check(state)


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
    """S004's postflop tree; bet frequencies and calling margins come from the profile, per street and spot."""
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
    si = street - 3
    hu = 0 if opponents == 1 else 1
    strong2 = hi >= 0.78 and lo >= 0.44
    monster = hi >= 0.90 and lo >= 0.56
    raises, checked, pfa = street_context(state)
    r = rnd(state, street)
    multi = 0.06 * hu
    if to_call == 0:
        if not state.can("raise"):
            return Action.check()
        who = 0 if pfa == state.seat else 1
        size = 0.0
        if monster or eq >= 0.8:
            size = P["big_size"]
        elif (si > 0 and strong2) or eq >= P["val"][si][who][hu]:
            size = P["bet_size"][si]
        elif r < P["air"][si][who][hu]:
            size = P["bet_size"][si]
        if size:
            return raise_to(state, high_bet + max(bb, int(pot * size))) or Action.check()
        return Action.check()
    odds = to_call / (pot + to_call)
    q = to_call / max(pot - to_call, 1)
    band = 0 if q < 0.4 else 1 if q < 0.75 else 2 if q < 1.2 else 3
    if state.can("raise") and (monster or (eq >= P["raise_eq"][si] + multi and lo >= P["raise_lo"])):
        return raise_to(state, high_bet + max(to_call, int((pot + to_call) * 0.8))) or Action.call()
    if raises >= 2:
        ok = monster or eq >= odds + P["rmargin"][si]
    else:
        ok = eq >= odds + P["margin"][si][band] or (street == 3 and eq >= odds and to_call <= bb)
    if not ok and to_call >= my.stack and odds <= 0.25 and eq >= odds + 0.05:
        ok = True  # Short all-in call at a good price.
    return Action.call() if ok else fold_or_check(state)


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
