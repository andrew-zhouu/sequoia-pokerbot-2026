"""Baseline bot for Pittsburgh: double-board hold'em, three hole cards, one discard before the river.

Lightweight and deterministic: no Monte Carlo. Hand strength on each board is a heuristic
"win probability vs one opponent" built from eval7's hand category, how the hole cards
improve on the board, and draws. The discard enumerates every river card for each of the
three two-card holdings on both boards (~250 evaluations, well under 1 ms).
"""
# S012 = S011 plus five modules, each marked "S012" where it lives (numbers are in those comments):
#   heads-up push/fold tables and reads (HU_*, hu_open, counters 20-26)   river and turn one-board bets and calls
#   (decide_postflop, street_context)   the limp trap (TRAP_*)   wide blind 3-bets above 25 bb (blind_3bet_wide)
#   priors and caps re-derived on rounds 7-11 ("S012 priors").

import os

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMBA_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

import json
from bisect import bisect_left
from itertools import combinations
from math import exp, log
from zlib import crc32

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


# S008 deep-stack (25 bb+) hand score (STRATEGY 4.1): high pairs and high-card content decide. No suited or connected
# bonus except a suited ace with a broadway card; pairs 22-99 and trips below TTT score low; three cards of one suit
# cost a little. It sorts our real deep results better than the Chen-style score: Spearman of the decile means of
# opened hands 0.99 / 0.60 / 0.99 against 0.98 / 0.44 / 0.92 (rounds 7-8 / 6 / 3-4), 3-bets 0.90 against 0.60, button
# opens 0.96 against 0.85 (its bottom decile -0.29 bb, Chen's +0.11).
_HC = (0, 0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.3, 1.6, 2.0, 4.2, 4.8, 5.5, 6.5, 10.0)


def deep_score(cards):
    cs = sorted(cards, key=lambda c: RANK[c[0]], reverse=True)
    a, b, c = RANK[cs[0][0]], RANK[cs[1][0]], RANK[cs[2][0]]
    if a == b or b == c:
        kick = c if a == b else a  # Trips: a == c, the third card is a dead out.
        if b >= 12:
            sc = 30.0 + 4 * b + (0.3 * _HC[kick] if a != c else -0.5)
        elif b >= 10:  # JJ ranks with the suited ace-broadway hands, TT with offsuit ace-broadway.
            sc = (b - 10) * 4.0 + 17.0 + (0.3 * _HC[kick] if a != c else -0.5)
        else:
            sc = 4.5 + 0.5 * _HC[b] + (0.5 * _HC[kick] if a != c else -1.0)
    else:
        sc = _HC[a] + _HC[b] + _HC[c]
        if a == 14 and b >= 10:
            sc += 6.0 if c >= 10 else 4.5 if cs[0][1] == cs[1][1] else 2.0
    if cs[0][1] == cs[1][1] == cs[2][1]:
        sc -= 1.0
    return sc


DEEP_SCORES = sorted(deep_score(h) for h in combinations(ALL, 3))  # All 22,100 hands, once at import.


def deep_percentile(cards):
    """Fraction of all three-card hands ranked below this one by the deep-stack score (0..1)."""
    return bisect_left(DEEP_SCORES, deep_score(cards) - 1e-9) / len(DEEP_SCORES)


# ---- Push/fold table (S008). PF (unpacked at the end of this file) maps the suit class of a three-card hand to
# (percentile, all-in pot share vs a random hand and vs top 50 / 30 / 20 / 12 / 6 % ranges, shove rank).
# Shove rank = percentile of 0.6 * share vs top 12% + 0.4 * share vs random: the order in which hands go all-in.
PF_WIDTHS = (1.0, 0.50, 0.30, 0.20, 0.12, 0.06)
# First-in shove fraction by effective stack (6 / 10 / 15 bb) and players behind (1, 2, 3, 4, 5+), measured on rounds
# 6-8 (30,000 tables) in tournament points (ICM equity after the hand minus before): shove against fold in the same
# cell, hands ordered by shove rank. Every rank band gains from the small blind and heads-up (+0.10 to +1.4 points per
# shove); with 3+ behind the bands below these widths lost 0.15 to 0.9 points per shove against a fold.
# S012 priors: re-derived on rounds 7-9 and 11 (40,000 of our tables), shove against fold in points. A cell moves only
# where the band it drops is negative in r9+r11 by about two standard errors (everyone folds 1-3 points less often
# than in r7+r8). Band dropped, points per shove, all four rounds / r9+r11: 6-10 bb, 2 behind 0.70-0.72 -0.51 / -0.28
# (n=472); 6-10 bb, 3 behind 0.40-0.45 -0.14 / -0.50 (n=825); 6-10 bb, 4 behind 0.35-0.45 -0.08 / -0.61 (n=764; r7+r8
# +0.43); 10-15 bb, 3 and 4 behind 0.20-0.26 -0.10 / -0.23 (n=3,888). Unchanged: the small blind (its weakest 15% of
# hands still makes +0.62 / +0.31 / +0.05 a shove at 6 / 10 / 15 bb), heads-up (every band +0.03 to +1.5), 6 bb or
# less, 5+ behind and 10-15 bb with 2 behind (0.45-0.60: -0.04 +/- 0.05, n=6,667).
SHOVE_PTS = ((6.0, (1.00, 0.75, 0.60, 0.60, 0.40)),
             (10.0, (1.00, 0.70, 0.40, 0.35, 0.28)),
             (1e9, (1.00, 0.60, 0.20, 0.20, 0.15)))
# (floor, cap) on the shove rank for calling an all-in, by chips at risk (under 6 / 10 / 15 / 25 bb, 25 bb+) and by what
# we have in the pot: rounds 7-8, call against fold in points. Bands above the cap lost 0.2 to 2.8 points per call
# (worst: calling a 15-25 bb re-shove after opening, -1.0 to -2.8 below the top 6%); bands inside the floor gained.
# S012 priors (rounds 7-9 and 11, points per call over a fold): 23 of the 25 cells hold (the band from floor to cap
# gains or is within one standard error of 0 in each). Moved: a cold call under 6 bb with the 10-16% band made -0.49
# +/- 0.22 (n=559; r9+r11 -0.70), so its cap is 0.10; calling a 15-25 bb re-shove after opening with the 4-5% band made
# -0.57 +/- 0.28 (n=908). RE_40: calling a re-shove of 40 bb+ after opening with the 1.5-2.5% band made -1.66 +/- 0.40
# (n=490; r9+r11 -2.36) while the top 1.5% made +5.74; it replaces 0.025 in decide_preflop for that one spot.
CALL_PTS = {"BB": ((0.40, 0.55), (0.14, 0.28), (0.06, 0.14), (0.03, 0.06), (0.03, 0.03)),
            "SB": ((0.14, 0.25), (0.06, 0.10), (0.05, 0.08), (0.03, 0.05), (0.03, 0.03)),
            "cold": ((0.06, 0.10), (0.05, 0.06), (0.03, 0.05), (0.03, 0.03), (0.03, 0.03)),
            "re": ((1.00, 1.00), (0.25, 0.28), (0.12, 0.14), (0.03, 0.04), (0.03, 0.03)),
            "HU": ((0.60, 0.90), (0.40, 0.60), (0.25, 0.40), (0.10, 0.22), (0.04, 0.10))}
RE_40 = 0.015
# S007: heads-up cap at 15-25 bb 0.16 -> 0.22 (rounds 7-8: our heads-up calls with the 74-85th percentile earned +1.6 to
# +1.75 bb over folding at 8-25 bb while we folded 60% there; the 15 best teams call 28% at 12-15 bb).
# Field first-in jam frequency by jam size (bb) and players behind the jammer: STRATEGY.md 3.4.
# S012 priors: the 6-10 and 10-15 bb rows are the field's frequencies in rounds 9-11 (1.5 million first-in chances,
# r11 double): the field shoves up to 5 points more often than in rounds 1-4 (.47 .33 .23 .19 .16 and .28 .17 .11 .08 .06).
# The other rows are not raw frequencies (r9-r11: .51 .36 .25 .20 .16 at 6 bb or less, .07 .05 .03 .02 .02 at 15-25 bb)
# and stay: the pot share our calls realized there is still above what these widths predict.
JAM_WIDTH = ((6.0, (0.60, 0.45, 0.38, 0.32, 0.26)),
             (10.0, (0.52, 0.37, 0.26, 0.20, 0.16)),
             (15.0, (0.33, 0.215, 0.14, 0.10, 0.08)),
             (25.0, (0.18, 0.11, 0.08, 0.06, 0.06)),
             (1e9, (0.10, 0.07, 0.06, 0.06, 0.06)))


def _pf_classes():
    """(key, hands in class) for every suit-isomorphism class, in packing order. Key = sorted ranks a<=b<=c
    (0 = deuce) and a suit pattern: 0 rainbow, 1 a+b suited, 2 a+c, 3 b+c, 4 all one suit (pairs: 0, or the
    pattern in which the kicker shares a suit with one of the paired cards)."""
    for a in range(13):
        for b in range(a, 13):
            for c in range(b, 13):
                for p in range(5):
                    if a < b < c:
                        n = (24, 12, 12, 12, 4)[p]
                    elif a == b == c:
                        if p:
                            continue
                        n = 4
                    elif (a == b and p in (0, 3)) or (b == c and p in (0, 1)):
                        n = 12
                    else:
                        continue
                    yield ((a * 13 + b) * 13 + c) * 5 + p, n


def _pf_unpack(b64):
    import base64
    raw = base64.b64decode(b64)
    rows = []
    for i, (key, n) in enumerate(_pf_classes()):
        v = [x / 255 for x in raw[7 * i:7 * i + 7]]
        rows.append((0.6 * v[5] + 0.4 * v[1], v[4], key, n, v))
    rows.sort()
    out, seen, total = {}, 0, sum(r[3] for r in rows)
    for _, _, key, n, v in rows:
        out[key] = tuple(v) + ((seen + n / 2) / total,)
        seen += n
    return out


def pf_row(cards):
    """PF entry of a three-card hand (card strings)."""
    (a, x), (b, y), (c, z) = sorted((RANK[q[0]] - 2, q[1]) for q in cards)
    if x == y:
        p = 4 if y == z else 1
    elif x == z:
        p = 3 if a == b else 1 if b == c else 2
    elif y == z:
        p = 3
    else:
        p = 0
    return PF[((a * 13 + b) * 13 + c) * 5 + p]


def pf_share(row, width):
    """All-in pot share against the top `width` of hands, linear between the table's range columns."""
    if width >= 1.0:
        return row[1]
    for i in range(1, 6):
        lo = PF_WIDTHS[i]
        if width >= lo:
            return row[i + 1] + (width - lo) / (PF_WIDTHS[i - 1] - lo) * (row[i] - row[i + 1])
    return row[6]


def chart(table, x, n):
    """Row of `table` for stack `x` (bb), column for `n` players behind (1..5+)."""
    col = min(5, max(1, n)) - 1
    for lim, row in table:
        if x <= lim:
            return row[col]
    return table[-1][1][col]


def jam_behind(state, seat):
    """Players left to act behind `seat` when it is first in preflop (1 = small blind, 2 = button, 3 = cutoff)."""
    live = [s.seat for s in state.seats if s.status != "busted"]
    n = len(live)
    if n <= 2 or seat not in live:
        return 1
    order = sorted(live, key=lambda s: (s - state.button - 1) % len(state.seats))
    i = order.index(seat)  # 0 = SB, 1 = BB, ..., n-1 = button
    return 1 if i < 2 else n + 1 - i


# ---- Heads-up push/fold (S012), solved for this variant. 819 million Monte Carlo deals (three hole cards, two boards
# that pay half each, both players discard after seeing both turns) give the pot share of every suit class against
# every other; fictitious play on the 1,755 classes solves "small blind shoves S bb or folds, big blind calls or
# folds" in chips (heads-up tournament equity is linear in chips). Equilibrium at 2 3 4 5 6 8 10 12 15 20 25 bb:
#   shove 97 85 78 75 72 68 64 60 55 48 41 %      call 100 99 91 77 67 54 45 39 32 24 20 %
# Field heads-up in rounds 9-11 (15 best teams / everyone else):
#   first-in shove 86/67 % at 3 bb, 83/66 at 5, 80/66 at 6, 74/62 at 8, 61/55 at 10, 52/41 at 12, 27/20 at 15, 17/13 at 20
#   call of a shove 87/54 % at 3 bb, 77/47 at 4, 66/41 at 5, 56/37 at 6, 48/33 at 8, 39/28 at 10, 35/25 at 12, 28/23 at 15
# The field calls less than equilibrium at every stack, so the small blind shoves wider than equilibrium against it
# (best response 100% up to 10 bb, 95% at 12, 79% at 15) and only narrows toward 55-85% against a seat seen calling at
# the best teams' rate or more (worth 0.02-0.06 bb a hand at 8-15 bb). The big blind calls at least the best response
# to 0.9 x the equilibrium shove frequency (the field's ratio at 3-10 bb), which is within 3 points of the equilibrium
# call share, and goes wider only against a seat that has shoved more than that.
# Scripts and outputs: hu_mc.py, hu_solve.py, hu_values.py, hu_field.py, hu_own.py, hu_own_bb2.py (S012 work directory).
HU_BB = (2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25)
HU_GRID = (0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
HU_EQ_SHOVE = (0.967, 0.85, 0.777, 0.746, 0.723, 0.681, 0.635, 0.601, 0.553, 0.48, 0.414)
HU_EQ_CALL = (1.0, 0.994, 0.911, 0.769, 0.667, 0.538, 0.45, 0.386, 0.316, 0.243, 0.196)
# How often the field called OUR heads-up shoves in rounds 9 and 11, by stack: the prior for a seat's call frequency.
HU_C0 = (0.656, 0.536, 0.476, 0.409, 0.385, 0.353, 0.304, 0.268, 0.25, 0.184, 0.176)
# Best call share (top x of the shove rank) against a seat that shoves the top f of hands: rows HU_BB, columns HU_GRID.
HU_CALL_BR = (
    (1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00),
    (0.61, 0.79, 0.92, 0.95, 0.97, 0.98, 0.99, 0.99, 1.00, 1.00, 1.00, 1.00),
    (0.22, 0.36, 0.51, 0.55, 0.62, 0.66, 0.79, 0.87, 0.88, 0.93, 0.95, 0.97),
    (0.14, 0.22, 0.31, 0.40, 0.48, 0.53, 0.61, 0.67, 0.75, 0.81, 0.87, 0.91),
    (0.13, 0.17, 0.22, 0.30, 0.37, 0.41, 0.52, 0.59, 0.66, 0.74, 0.78, 0.86),
    (0.10, 0.14, 0.17, 0.22, 0.25, 0.31, 0.41, 0.51, 0.56, 0.61, 0.68, 0.78),
    (0.09, 0.13, 0.15, 0.19, 0.22, 0.25, 0.34, 0.41, 0.52, 0.56, 0.61, 0.68),
    (0.07, 0.11, 0.14, 0.17, 0.21, 0.25, 0.31, 0.41, 0.47, 0.53, 0.61, 0.67),
    (0.06, 0.10, 0.13, 0.16, 0.17, 0.22, 0.28, 0.34, 0.41, 0.51, 0.56, 0.61),
    (0.06, 0.10, 0.13, 0.14, 0.17, 0.19, 0.25, 0.31, 0.41, 0.47, 0.52, 0.59),
    (0.06, 0.09, 0.11, 0.14, 0.16, 0.17, 0.25, 0.30, 0.37, 0.41, 0.51, 0.56))
# Best shove share (top x of the shove rank) against a seat that calls the top c of hands.
HU_SHOVE_BR = (
    (1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 0.97),
    (1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 0.97, 0.90, 0.86),
    (1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 0.99, 0.93, 0.83, 0.78, 0.78),
    (1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 0.93, 0.81, 0.74, 0.68, 0.68),
    (1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 0.95, 0.81, 0.68, 0.67, 0.67, 0.67),
    (1.00, 1.00, 1.00, 1.00, 0.99, 0.95, 0.75, 0.62, 0.59, 0.59, 0.59, 0.61),
    (1.00, 1.00, 1.00, 0.99, 0.89, 0.75, 0.59, 0.56, 0.53, 0.56, 0.56, 0.59),
    (1.00, 1.00, 0.99, 0.87, 0.67, 0.59, 0.52, 0.48, 0.51, 0.52, 0.53, 0.56),
    (1.00, 0.99, 0.79, 0.61, 0.52, 0.48, 0.41, 0.41, 0.47, 0.48, 0.52, 0.56),
    (0.98, 0.66, 0.48, 0.40, 0.37, 0.35, 0.34, 0.37, 0.41, 0.42, 0.48, 0.52),
    (0.66, 0.41, 0.33, 0.30, 0.30, 0.30, 0.30, 0.34, 0.37, 0.41, 0.47, 0.52))
HU_WC, HU_WF = 2.0, 3.0  # Prior weights of the two heads-up reads, in expected calls / expected shoves (about 5 hands each).
HU_LAM = 0.9  # The field shoves 0.81-0.94 of the equilibrium frequency at 3-10 bb: the prior for a seat's shove ratio.
# Heads-up small blind at 15-21 bb: the top HU_INDUCE of hands raise small (they call a re-shove); the hands below
# shove, raise small or fold by expected value (hu_open). Our own small raises there in rounds 7-11, by shove rank
# (fold = -0.5 bb): top 22% +1.24 / +1.04 bb at 15-18 / 18-21 bb, 60-78th percentile -0.26 / -0.40, 40-60th -0.50 /
# -0.67, 22-40th -0.76 / -0.85, bottom 22% -0.79 / -0.48 (15,600 raises, 37-43% of them re-raised). Our shoves at
# 12-15 bb made +0.33 / -0.02 / -0.03 / -0.42 bb in the same four lower bands (11,300 shoves).
# HU_PF, HU_P3: how the field answered our heads-up small raises at 15-21 bb in rounds 9 and 11 (fold 35%, re-raise
# 42%), the prior for a seat (counters 24-26, weight HU_WR raises).
HU_JAM_MAX, HU_INDUCE = 21.0, 0.22
HU_PF, HU_P3, HU_WR = 0.35, 0.42, 6.0
# Heads-up big blind against one small raise at 22 bb or less: re-shove whenever the opener's fold rate makes it worth
# HU_RESHOVE bb more than a fold. Rounds 9-11, teams grouped by how often they re-shove at 9-25 bb (under 15% / 15-30 /
# 30-45 / 45-60 / 60-75 / 75%+): -0.38 / -0.18 / +0.07 / +0.22 / +0.47 / +0.71 bb per raise faced; the last group
# re-shoves 87% for +0.94 bb a shove. Openers fold 63% (the best teams 58%) under 13 bb and 77% (73%) at 13-25 bb.
HU_RESHOVE_MAX, HU_RESHOVE = 22.0, 0.4


def hu_lin(ys, s):
    """Value at a stack of `s` bb of a row given at the stacks HU_BB, linear in between."""
    i = 1
    while i < 10 and s > HU_BB[i]:
        i += 1
    lo = HU_BB[i - 1]
    t = (s - lo) / (HU_BB[i] - lo)
    return ys[i - 1] + (ys[i] - ys[i - 1]) * (0.0 if t < 0 else 1.0 if t > 1 else t)


def hu_br(table, s, f):
    """HU_CALL_BR / HU_SHOVE_BR at a stack of `s` bb against an opponent frequency `f`, linear both ways."""
    j = 1
    while j < 11 and f > HU_GRID[j]:
        j += 1
    g = HU_GRID[j - 1]
    u = (f - g) / (HU_GRID[j] - g)
    u = 0.0 if u < 0 else 1.0 if u > 1 else u
    i = 1
    while i < 10 and s > HU_BB[i]:
        i += 1
    lo = HU_BB[i - 1]
    t = (s - lo) / (HU_BB[i] - lo)
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    a, b = table[i - 1], table[i]
    return (1.0 - t) * (a[j - 1] + u * (a[j] - a[j - 1])) + t * (b[j - 1] + u * (b[j] - b[j - 1]))


def hu_call_rate(v, eff_bb):
    """A big blind's call frequency against a heads-up shove: the field's for this stack (HU_C0) scaled by the calls
    seen / calls expected from this seat (counters 20, 21)."""
    return hu_lin(HU_C0, eff_bb) * (v[20] + HU_WC) / (v[21] / 16.0 + HU_WC)


def hu_open(v, row, eff_bb):
    """Heads-up small blind at 15-21 bb with a hand under the top HU_INDUCE: 1 = shove, -1 = fold, 0 = keep the
    small-raise rules. Chips against a fold (-0.5 bb): the shove wins 1 bb uncalled and its pot share against the
    calling range otherwise; the small raise wins 1 bb when the big blind folds, is counted as losing its 2.2 bb when
    re-raised (a little pessimistic for the 60-78th percentile: we call a heads-up re-shove with our top 30-40%)
    and makes about 4 x (rank - 0.45) bb when called (fitted on the realized results by rank band above)."""
    r7 = row[7]
    if r7 >= 1 - HU_INDUCE:
        return 0
    pf = (v[25] + HU_WR * HU_PF) / (v[24] + HU_WR)
    p3 = (v[26] + HU_WR * HU_P3) / (v[24] + HU_WR)
    ev_r = pf + (1.0 - pf - p3) * 4.0 * (r7 - 0.45) - 2.2 * p3
    c = min(1.0, hu_call_rate(v, eff_bb))
    ev_s = 1.0 - c + c * eff_bb * (2.0 * pf_share(row, max(0.06, c)) - 1.0)
    if ev_s >= max(ev_r, -0.4):
        return 1
    return -1 if ev_r < -0.5 else 0


# ---- Exact tournament equity (S009): Malmuth-Harville ICM for our seat, used for all-in decisions with 3-6 alive.
# icm() reproduces the organizers' equity_before to 0.0001 points on 34,032 seat-hands of round 8.
# Chance that everyone folds to a first-in jam, by jam size (bb) and players behind (STRATEGY.md 3.4), kept as a hazard
# (-log) so that it can be split over the seats behind.
# S012 priors: measured again on the newest rounds (was rounds 1-4: .594 .461 .431 .389 .306 / .769 .693 .662 .611
# .548 / .803 .748 .721 .676 .607 / .798 .753 .726 .682 .605 / .804 .746 .734 .714 .648). 6-10 and 10-15 bb: our own
# first-in shoves in r9 and r11 (r11 double; 33,000 and 59,000 shoves; the field's shoves agree within 0.02).
# 6 bb or less: mean of ours and the field's. 15 bb+: the field's shoves in r9-r11 (we do not shove there).
# With 2-4 behind at 6-10 bb everyone folds 3-4 points less often than this table said.
P_ALLFOLD = ((6.0, (0.620, 0.410, 0.370, 0.310, 0.255)),
             (10.0, (0.776, 0.650, 0.634, 0.581, 0.548)),
             (15.0, (0.829, 0.740, 0.724, 0.678, 0.643)),
             (25.0, (0.884, 0.787, 0.773, 0.732, 0.700)),
             (1e9, (0.901, 0.832, 0.810, 0.795, 0.723)))
JAM_HAZ = tuple((lim, tuple(-log(p) for p in row)) for lim, row in P_ALLFOLD)
ICM_SPLIT = 1.9  # P(one board each) = ICM_SPLIT * e * (1 - e): see _allin_ev.
ICM_LO, ICM_HI = 3, 6  # Players alive for which the exact calculation is used (heads-up is chip EV, 7-8 keep S008).


def icm_exact(state, alive):
    """icm() is exact for the first three places only: with 5-6 alive and a fourth paid place, keep the S008 rules."""
    return ICM_LO <= alive <= ICM_HI and (alive <= 4 or sum(1 for p in state.config.payouts if p > 0) <= 3)


def icm(stacks, h, pay):
    """Malmuth-Harville tournament equity (payout points) of the player at index `h` of `stacks` (chips of every
    player still alive; zeros are players who just busted). Exact for the first three places; the chance of finishing
    lower is spread evenly over the remaining places. A hero without chips gets the payout of the place he busts in.
    1.7 microseconds for 6 players, 2.6 for 8."""
    mine = stacks[h]
    oth = [s for s in stacks if s > 0]
    npay = len(pay)
    if mine <= 0:
        m = len(oth)
        return pay[m] if m < npay else 0.0
    oth.remove(mine)
    m = len(oth)
    if m == 0:
        return pay[0]
    total = mine + sum(oth)
    if npay < 2:
        return mine / total * pay[0]
    inv = [1.0 / (total - a) for a in oth]
    s2 = 0.0
    for a, ia in zip(oth, inv):
        s2 += a * ia
    eq = pay[0] + pay[1] * s2
    if npay > 2 and m > 1:
        s3 = 0.0
        for i in range(m - 1):
            a = oth[i]
            ia = inv[i]
            ra = total - a
            for j in range(i + 1, m):
                b = oth[j]
                s3 += a * b * (ia + inv[j]) / (ra - b)
        eq += pay[2] * s3
        if npay > 3 and m > 2:  # Places 4+: the leftover probability, evenly.
            eq += (total / mine - 1.0 - s2 - s3) * sum(pay[3:m + 1]) / (m - 2)
    return mine / total * eq


def _allin_ev(st, h, v, hw, vw, hs, vs, hl, vl, e, pay):
    """Tournament equity after an all-in between seats `h` and `v` when our pot share is `e`: we scoop (hw, vw), win
    one board each (hs, vs) or lose both (hl, vl). Two-player preflop all-ins in rounds 6-8 (282,000 showdowns) were
    scooped 51% of the time and split 49%, so P(split) = ICM_SPLIT * e * (1 - e) and P(scoop) = e - P(split) / 2."""
    ps = ICM_SPLIT * e * (1.0 - e)
    pw = e - 0.5 * ps
    st[h] = hw
    st[v] = vw
    ev = pw * icm(st, h, pay)
    st[h] = hs
    st[v] = vs
    ev += ps * icm(st, h, pay)
    st[h] = hl
    st[v] = vl
    return ev + (1.0 - pw - ps) * icm(st, h, pay)


def icm_call(st, h, v, behind, mine, vt, dead, e, pay):
    """Tournament points gained by calling an all-in from seat index `v` instead of folding. `st`: chips behind of
    every live seat (scratch list), `behind`/`mine`: ours without/with the bet, `vt`: the shover's chips with the
    bet, `dead`: other money in the pot, `e`: our pot share at showdown. A fold gives the pot to the shover."""
    c = mine if mine < vt else vt  # What each of us can lose.
    st[h] = behind
    st[v] = vt + mine - behind + dead
    fold = icm(st, h, pay)
    return _allin_ev(st, h, v, mine + c + dead, vt - c, mine + 0.5 * dead, vt + 0.5 * dead,
                     mine - c, vt + c + dead, e, pay) - fold


def icm_shove(st, h, behind, mine, blinds, callers, row, pay):
    """Tournament points gained by a first-in shove instead of a fold. `st`: chips behind of every live seat (scratch
    list), `behind`/`mine`: ours without/with our blind, `blinds`: money posted by the others, `callers`: (seat index,
    chips with blind, blind, call hazard) for every seat still to act, `row`: our PF entry. At most one caller, who
    holds the top `hazard` of hands (6-40%). A fold leaves the blinds where they are (ours goes to the big blind)."""
    big, big_b = -1, -1
    for j, tj, bj, hz in callers:
        st[j] = tj
        if bj > big_b:
            big, big_b = j, bj
    st[h] = behind
    if mine > behind and big >= 0:
        st[big] += mine - behind
    fold = icm(st, h, pay)
    for j, tj, bj, hz in callers:
        st[j] = tj - bj
    st[h] = mine + blinds
    alone = icm(st, h, pay)
    ev = hsum = 0.0
    for j, tj, bj, hz in callers:
        c = mine if mine < tj else tj
        dead = blinds - bj
        e = pf_share(row, 0.06 if hz < 0.06 else 0.40 if hz > 0.40 else hz)
        ev += hz * _allin_ev(st, h, j, mine + c + dead, tj - c, mine + 0.5 * dead, tj + 0.5 * dead,
                             mine - c, tj + c + dead, e, pay)
        st[j] = tj - bj
        hsum += hz
    if hsum <= 0:
        return alone - fold
    paf = exp(-hsum)
    return paf * alone + (1.0 - paf) * ev / hsum - fold


def shove_gain(state, m, my, row, waiting, bb):
    """icm_shove on the live state: the all-fold hazard for the jam size against each seat behind is split
    2.1 : 1.45 : 1 between big blind, small blind and the other seats and scaled by the seat's own call-a-jam counter.
    S012 priors (was 3 : 2 : 1 from rounds 1-4): calls of OUR first-in shoves in rounds 9-11, first action with nobody
    in yet: 18.1 / 12.2 / 8.5% at 6-10 bb (50,000 / 37,000 / 31,000 chances) and 13.7 / 9.5 / 6.7% at 10-15 bb
    (51,000 / 41,000 / 45,000)."""
    live = [s for s in state.seats if s.status != "busted"]
    st = [s.stack for s in live]
    mine = my.stack + my.bet
    k = len(waiting)
    h, blinds, wsum, callers = 0, state.pot - my.bet, 0.0, []
    for j, s in enumerate(live):
        if s.seat == state.seat:
            h = j
        elif s.seat in waiting:
            u = 2.1 if s.bet >= bb else 1.45 if s.bet > 0 else 1.0
            wsum += u
            v = seat_stat(m, s.seat)
            tj = s.stack + s.bet
            adj = rate(v[7], v[6], PRIOR_CALLJAM) / PRIOR_CALLJAM
            callers.append((j, tj, s.bet, chart(JAM_HAZ, min(mine, tj) / bb, k) * u * max(0.5, min(2.0, adj))))
    callers = [(j, tj, bj, hz / wsum) for j, tj, bj, hz in callers]
    return icm_shove(st, h, my.stack, mine, blinds, callers, row, state.config.payouts)


def call_gain(state, my, shover, e):
    """icm_call on the live state: everything in the pot that is not ours or the shover's is dead money."""
    live = [s for s in state.seats if s.status != "busted"]
    st = [s.stack for s in live]
    h = v = 0
    for j, s in enumerate(live):
        if s.seat == state.seat:
            h = j
        elif s.seat == shover.seat:
            v = j
    return icm_call(st, h, v, my.stack, my.stack + my.bet, shover.stack + shover.bet,
                    max(0, state.pot - my.bet - shover.bet), e, state.config.payouts)


# Fraction of hands to open when folded to us, by players still to act behind us.
OPEN = {0: 1.0, 1: 0.72, 2: 0.50, 3: 0.38, 4: 0.30, 5: 0.24, 6: 0.19, 7: 0.15, 8: 0.13, 9: 0.12}
# S008 caps on the small first-in raise below 40 bb, by players behind. Each cap sits where our real result per
# 5%-of-range bin crosses zero. 15-25 bb (rounds 6-8): the opens these caps fold made -0.19 / -0.20 / -0.34 / -0.37 /
# -0.42 bb a hand with 2 / 3 / 4 / 5 / 6 behind (47,277 hands, -0.25 +/- 0.02 overall, negative in each round) and
# -0.20 points of equity against +0.06 for the hands we folded there.
# S012 priors: the caps above sat where the CHIPS cross zero. In tournament points over a fold (rounds 7-9 and 11,
# 114,000 raises) the crossing is tighter, and the field now re-raises an open more often than in rounds 7-8 (big
# blind at 15-25 bb 19.6 -> 24.2%, at 40 bb+ 14.2 -> 18.8%). Bands these caps now fold, points per raise, all four
# rounds / r9+r11: button 15-20 bb 13-22% -0.18 / -0.24 (n=4,516); button 20-25 bb 22-27% -0.18 / -0.17 (n=1,589);
# 3 behind 11-16% -0.32 / -0.28 (n=4,178); 5 behind 9-11% -0.38 / -0.68 (n=1,046). 4 and 6 behind stay (9-13% -0.06
# +/- 0.07 and 5-9% -0.14 +/- 0.12). The points maximum is tighter still (0.11 / 0.12 / 0.08 / 0.10 / 0.05 / 0.05 for
# button 15-20, button 20-25, 3, 4, 5, 6 behind), but the bands in between are within 1.5 standard errors of 0.
OPEN_15 = {2: 0.13, 3: 0.11, 4: 0.13, 5: 0.09, 6: 0.09}
OPEN_15_BTN20 = 0.22  # Button at 20-25 bb (was 0.27).
# 25-40 bb, 5+ alive (deep ranking, rounds 7-8): the opens these caps fold made -0.13 / -0.27 / -0.20 / -0.42 bb with
# 3 / 4 / 5 / 6 behind (11,354 hands, -0.22 +/- 0.05; -0.13 points of equity against +0.03 for folding).
# The button stays at 50% (0.50-0.80 broke even), and 40 bb+ is unchanged (its marginal bins made -0.1 to +0.2).
# S012 priors, same sample in points: 3 behind 14-22% -0.10 +/- 0.04 (n=3,320; r9+r11 -0.18); 4 behind 11-14%
# -0.14 +/- 0.05 (n=2,186; r9+r11 -0.20); 6 behind 7-8% -0.34 +/- 0.14 (n=730); 5 behind 5-10% -0.03 +/- 0.06 (stays).
OPEN_25 = {3: 0.14, 4: 0.11, 5: 0.10, 6: 0.07}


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

# S012 priors: every prior below is the field's value in rounds 9-11 (opponent seats, 30,000 tables, counted exactly as
# update_stats counts). Old values (practice rounds): open .25 / .40 / .58, shove .03 / .12 / .24, fold to a re-raise .61.
#   open: 5+ alive .253 / .257 / .242 (r9 / r10 / r11), 3-4 alive .443 / .446 / .444, heads-up .695 / .719 / .703.
#   shove: .033 / .035 / .034, .134 / .134 / .141, .269 / .280 / .277.
#   opener folds to the first re-raise: .708 / .711 / .683 / .682 / .681 in r7..r11 (to a re-shove it must call
#     10-15 bb for: 74 -> 70%; 15-25 bb: 79 -> 76%).
#   call or raise after a shove: .192 / .194 / .197 / .201 / .202 in r7..r11, up in every round, so the prior is the
#     r11 value plus half the mean step (one round ahead, +0.001).
PRIOR_OPEN = {"5+": 0.25, "3-4": 0.44, "HU": 0.70}
PRIOR_SHOVE = {"5+": 0.034, "3-4": 0.135, "HU": 0.275}
PRIOR_F3 = 0.68
PRIOR_CALLJAM = 0.203
PRIOR_W = 8.0

# S008 adaptive. Extra counter pairs per seat (chances, times it happened), appended to the eight above:
#   8,9 big blind's first action against one non-all-in raise / folded   10,11 first action against one raise / 3-bet
#   12,13 faced a flop bet / folded   14,15 faced a turn or river bet / folded   16,17 could bet (no bet yet) / bet
#   18,19 saw a flop / showed down
# S012 heads-up reads (hands of 25 bb or less; the "expected" sums are in sixteenths so that they fit a byte):
#   20,21 calls of a first-in shove as the big blind / calls expected at the field's rate for those stacks (HU_C0)
#   22,23 first-in shoves as the small blind / shoves expected at equilibrium for those stacks (HU_EQ_SHOVE)
#   24,25,26 faced a first-in small raise as the big blind (any stack) / folded / re-raised
# Priors are the r7+r8 field means over 148k opponent seats; each weight is the prior weight that best predicts a seat's
# later actions from its first 20-40 hands (Brier score). Team sd and chances per seat in 40 hands in brackets.
NS = 27
ACT = ("fold", "check", "call", "raise")
# S012 priors, r7 / r8 / r9 / r10 / r11 pooled over opponent actions: big blind folds to one raise .623 / .606 / .604 /
# .596 / .591 (down in every round: r11 scaled to the old definition is 0.605, one more half step gives 0.60);
# re-raise of one raise .114 / .119 / .120 / .139 / .139 (0.12 -> 0.14); fold to a turn or river bet .303 / .290 /
# .304 / .303 / .335 (0.30 -> 0.31); fold to a flop bet .397 / .374 / .388 / .367 / .390 and bet frequency .428 / .424 /
# .424 / .407 / .426 did not move. A_BBF and A_3B keep the r7+r8 means: steal_adjust was fitted in absolute terms
# around them, so a seat we know nothing about is now expected to fold its big blind 3 points less and to re-raise
# 2 points more often than the seats that fit was made on. What that folds at 40 bb+ with 5+ alive (20-28% of hands
# with 3 behind, 15-22% with 4, 11.5-18% with 5, 9-14% with 6) made -0.11 / -0.05 / -0.06 / -0.03 points per raise
# over a fold in r9+r11 (n=1,402 / 2,191 / 1,779 / 3,136; r7+r8: -0.01 / -0.02 / -0.04 / -0.06).
P_BBF, W_BBF = 0.60, 8.0    # [sd 0.19, 3.5 chances] a 40-hand sample cuts the error 4.4%; best weight 6-8.
P_3B, W_3B = 0.14, 16.0     # [sd 0.10, 15 chances] error -2.1%; best weight 16.
A_BBF, A_3B = 0.63, 0.12
P_FFB, W_FFB = 0.385, 6.0   # [sd 0.18, 1.5 chances] error -3.1%; best weight 6.
P_LFB, W_LFB = 0.31, 12.0   # [sd 0.13, 1.6 chances] error -1.3%; best weight 12. Team-level correlation with the flop: 0.70.
P_BET, W_BET = 0.43, 10.0   # [sd 0.18, 6 chances] error -5.7%; best weight 8-12.
# Showdown frequency (18,19) is tracked but drives nothing: sd 0.09, best weight 32-64, error -0.3%.

# Shove-or-fold below these effective stacks (BB); above them, normal small raises.
JAM_LATE = 15
JAM_EARLY = 15


def bucket(state):
    n = sum(1 for s in state.seats if s.status != "busted")
    return "HU" if n <= 2 else "3-4" if n <= 4 else "5+"


def rate(num, den, prior):
    return (num + PRIOR_W * prior) / (den + PRIOR_W)


# Memory layout (S008): [MAGIC, seats n, n * NS counter bytes (0-255), JSON {"k": stacks, "p": parse state}]. The counters
# went from 64 to 160 numbers; as JSON that costs 9 us more per call than the whole S007 memory, as bytes it costs less.
MAGIC = 0xA9  # S012: 27 counters per seat (0xA8 had 20).
SEAT_KEYS = tuple(str(i) for i in range(256))
ZEROS = bytes(NS)


def load_memory(memory, state):
    m = None
    try:
        if memory and memory[0] == MAGIC:
            n = memory[1]
            j = json.loads(memory[2 + n * NS:])  # Raises on a cut blob: the JSON tail is then missing or partial.
            if isinstance(j, dict) and isinstance(j.get("k"), dict) and (j.get("p") is None or isinstance(j["p"], dict)):
                # [*x] and not list(x): a list() call is counted by the garbage collector and its release is not (it
                # goes to the free list), so eight of them per decision brought collections into act() 9 times as often.
                m = {"s": {SEAT_KEYS[i]: [*memory[2 + i * NS:2 + (i + 1) * NS]] for i in range(n)},
                     "k": j["k"], "p": j.get("p")}  # Last known stack per seat (from `stack` events); hand in progress.
    except Exception:
        m = None
    if m is None:  # Empty, cut, corrupt or old-shape (S007 JSON) memory: start over.
        m = {"s": {}, "k": {}, "p": None}
    try:
        if len(state.events) > 1200:
            # Optional verifier guard: a backlog this long (two seats min-raising each other 500 bb+ deep) costs more
            # than the decision budget at 0.3-0.45 us an event, so its reads are dropped. Never reached at 100 bb.
            m["p"] = None
        else:
            update_stats(m, state)
    except Exception:
        m["p"] = None
    return m


def dump_memory(m, n):
    stats = m["s"]
    try:
        body = b"".join([bytes(stats.get(SEAT_KEYS[i]) or ZEROS) for i in range(n)])
    except ValueError:  # A counter passed 255: halve that seat's whole record (every ratio keeps, old hands fade).
        for v in stats.values():
            while max(v) > 255:
                v[:] = [x >> 1 for x in v]
        body = b"".join([bytes(stats.get(SEAT_KEYS[i]) or ZEROS) for i in range(n)])
    return bytes((MAGIC, n)) + body + json.dumps({"k": m["k"], "p": m["p"]}, separators=(",", ":")).encode()


def update_stats(m, state):
    stats, stacks, p = m["s"], m["k"], m["p"]
    start = state.config.starting_stack
    for e in state.events:
        kind = e.kind
        if kind == "hand":
            p = {"pre": 1, "r": [], "a": [], "j": None, "cj": [], "f3": 0,
                 "bb": None, "bl": 0, "in": [], "st": 0, "b": 0, "sd": [], "h": 0}
        elif kind == "stack" and e.seat is not None:
            stacks[str(e.seat)] = e.amount
        elif not p:
            continue
        elif kind in ACT:
            if e.seat is None:
                continue
            s = str(e.seat)
            st = stats.get(s)
            if st is None:
                st = stats[s] = [0] * NS
            if p["pre"]:
                if s not in p["a"]:
                    h = p.get("h")
                    if h:  # S012: the big blind's answer to a heads-up first-in shove (h > 0) or small raise.
                        if h > 0:
                            st[20] += kind != "fold"
                            st[21] += h
                        else:
                            st[24] += 1
                            st[25] += kind == "fold"
                            st[26] += kind == "raise"
                        p["h"] = 0
                    elif not p["a"] and s in p["in"] and s != p["bb"] and p["bl"] > 0:
                        # S012: the first seat to act posted a blind, so the hand is heads-up and this is the small
                        # blind (with three or more alive the first seat to act has posted nothing).
                        x = min(stacks.get(s, start), stacks.get(p["bb"], start)) / p["bl"]
                        jam = kind == "raise" and e.amount >= 0.9 * x * p["bl"]
                        if x <= 25:
                            st[23] += int(16 * hu_lin(HU_EQ_SHOVE, x) + 0.5)
                            if jam:
                                st[22] += 1
                                p["h"] = int(16 * hu_lin(HU_C0, x) + 0.5)
                        if kind == "raise" and not jam:
                            p["h"] = -1
                    p["a"].append(s)
                    st[4] += 1
                    nr = len(p["r"])
                    if not nr:
                        st[0] += 1
                        st[1] += kind == "raise"
                    elif nr == 1 and p["j"] is None:  # First action against exactly one raise that is not a shove.
                        st[10] += 1
                        st[11] += kind == "raise"
                        if s == p["bb"]:
                            st[8] += 1
                            st[9] += kind == "fold"
                    if kind != "fold" and s not in p["in"]:
                        p["in"].append(s)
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
                elif kind == "fold" and s in p["in"]:
                    p["in"].remove(s)
            else:
                if p["b"]:  # Facing a bet or raise on this street.
                    i = 12 if p["st"] <= 1 else 14
                    st[i] += 1
                    st[i + 1] += kind == "fold"
                else:
                    st[16] += 1
                    st[17] += kind == "raise"
                if kind == "raise":
                    p["b"] = 1
        elif kind == "board":
            if e.amount != 2:  # Board 1's cards open each street.
                if p["pre"]:
                    p["pre"] = 0
                    for s in p["in"]:
                        st = stats.get(s)
                        if st:
                            st[18] += 1
                    p["in"] = []
                p["st"] += 1
                p["b"] = 0
        elif kind == "blind":
            if e.seat is not None:
                s = str(e.seat)
                if e.amount >= p["bl"]:  # The big blind is the largest post (heads-up it is posted first).
                    p["bl"], p["bb"] = e.amount, s
                if s not in p["in"]:
                    p["in"].append(s)
        elif kind == "show":
            if e.seat is not None and not p["pre"]:
                s = str(e.seat)
                st = stats.get(s)
                if st and s not in p["sd"]:
                    p["sd"].append(s)
                    st[19] += 1
    m["p"] = p


def seat_stat(m, seat):
    v = m["s"].get(str(seat))
    return v if isinstance(v, list) and len(v) == NS else [0] * NS


def est(v, i, prior, w):
    """Rate from the counter pair v[i] (chances), v[i + 1] (hits), shrunk to the field prior with weight w."""
    return (v[i + 1] + w * prior) / (v[i] + w)


def steal_adjust(state, m, k, bb, alive):
    """S008 adaptive: multiplier on the first-in raising range from what the seats still to act have shown.
    r7+r8 (S005, above 15 bb), result per raise by the big blind's long-run fold-to-raise and our hand percentile:
    small blind (a fold costs 0.5 bb): big blind folds under 45%: bottom hands (28-45th percentile) -1.08 bb, 45-60th
      -1.10, 60-80th -0.54, top 20% +1.00; folds 45-60%: -0.62 / -0.37 / -0.25 / +0.82; folds 60-72%: -0.15 / -0.02 /
      -0.13 / +0.75; folds 72%+: +0.13 / +0.24 / +0.29 / +0.87. So top ~40% against the first group, everything against the last.
    button (a fold costs 0 and gains 0.01-0.09 points): 45-60th / 60-80th percentile -0.50 / -0.45 bb when the big blind
      folds under 45%, -0.52 / -0.33 at 45-60%, -0.19 / -0.04 at 60-72% (-0.13 / -0.08 points), +0.29 / +0.30 at 72%+;
      the top 20% makes +1.0 to +1.4 everywhere. At 3-5 handed the 45-80th percentile loses points against every group.
    3-bets: our raises made +0.93 / +0.74 / +0.61 / +0.33 bb (+0.20 / +0.15 / +0.10 / 0.00 points) when the big blind
      3-bets under 6% / 6-12 / 12-20 / 20%+."""
    acted = {e.seat for e in state.history if e.kind in ACT}
    waiting = [s for s in state.seats if s.seat != state.seat and s.status == "active" and s.seat not in acted]
    if not waiting:
        return 1.0
    x = 0.0
    for s in waiting:  # Excess 3-bet probability behind us.
        x -= 2.0 * (est(seat_stat(m, s.seat), 10, P_3B, W_3B) - A_3B)
    lo, hi = 0.70, 1.10
    if k <= 2:
        big = max(waiting, key=lambda s: s.bet)
        if big.bet >= bb:
            d = est(seat_stat(m, big.seat), 8, P_BBF, W_BBF) - A_BBF
            if k == 1:  # 0.88 of hands at the prior (S006), 0.40 against a big blind expected to fold 42%, 0.97 at 67%+.
                # S012 priors: measured from the new prior, so an unknown big blind still gets 0.88 less the re-raise
                # term. Our small-blind raises in r9+r11 with the 78-88% band still made +0.05 +/- 0.02 points over a
                # fold at 40 bb+ (n=1,183) and the 63-72% band +0.06 +/- 0.04 at 15-25 bb (n=809), 5+ alive.
                x += 2.6 * (d + A_BBF - P_BBF)
                lo = 0.45
            else:  # Button: 0.40 of hands against an unknown big blind (S007: 0.50), 0.22 at 55%, 0.60 at 72%+.
                # S012 priors: d is measured from the r7+r8 mean, so an unknown big blind (0.60) now gives about 0.29.
                # Our button raises with the 29-40% band, points over a fold: at 40 bb+ +0.02 +/- 0.02 in r7+r8 and
                # -0.03 +/- 0.01 in r9+r11 (n=3,145); at 25-40 bb -0.01 and -0.09 +/- 0.03 (n=1,896).
                x += 4.5 * d - (0.35 if alive <= 5 else 0.20)
                lo, hi = 0.45, (1.0 if alive <= 5 else 1.25)
    return max(lo, min(hi, 1.0 + x))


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


def sh_open_cap(alive, k, eff_bb, bubble, covers):
    """S008, 4 or fewer alive: the largest share of hands worth playing first in from the cutoff (3 behind) and the
    button (2 behind), or None. `covers`: our stack is larger than every opponent still in the hand (we cannot bust).
    Rounds 6-8 (30,000 tables), tournament points per 100 hands of the hand band against a fold in the same seat,
    stack and cover state (chips say otherwise at 15 bb or less: those shoves win 0.3-0.7 bb). The 15 best teams
    fold 69-74% in the cutoff and 50-57% on the button; we folded 17-62% and 7-50%."""
    if alive == 4 and k == 3:  # Cutoff.
        if eff_bb > 15:
            # Raises below the 88th percentile: -4 to -12 covering (fold +8), -10 to -39 covered (fold +14, and the
            # 88-94th percentile makes -5).
            return 0.12 if covers else 0.08
        if bubble and not covers:
            # Covered on the bubble: 8-15 bb shoves below the 88th percentile make -14 to -83 against +27 for a fold;
            # under 8 bb, below the 80th percentile, -12 to -107 against +46. Covering, every band beats a fold by 12+.
            return 0.08 if eff_bb > 8 else 0.155
    elif alive == 4 and k == 2:  # Button.
        if eff_bb > 15:
            return None if covers else 0.12  # Covered, 50-88th percentile: -18 to -25 (fold +10). Covering: -1 to +8 (fold +6).
        if bubble and not covers and eff_bb > 8:
            return 0.27  # Covered, 8-15 bb shoves below the 70th percentile: -12 against +18. Covering: +24 to +50 (fold +8).
    elif alive == 3 and k == 2 and eff_bb > 15:
        # Raises with the 50-80th percentile: -15 to -18 covered (fold +6), -4 to -10 covering (fold +5); they are
        # re-raised 41% of the time and lose 0.1-0.3 bb.
        return 0.22 if covers else 0.16
    return None


def blind_3bet_wide(state, big, opener, mine, bb, alive, eff_bb, open_rate, f3):
    """S012: share of hands a blind 3-bets (3x, not all-in) over ONE open with nobody else in, above 25 bb, by the
    opener's seat (players left behind him when he raised: 1 small blind, 2 button, 3 cutoff, 4 hijack, 5+ early).
    Rounds 9 and 11 for the field, rounds 7-9 and 11 for us; 5+ alive unless stated; tournament points against a fold
    in the same cell (a 3-bet that is given up costs 2.2 points at 25-40 bb and 1.1 at 40 bb+, an open that folds
    wins 1.25 and 0.65, so a hand that never wins once the opener continues needs 63-64% folds).
    - Openers fold to a big-blind 3-bet 85-87% from the small blind, 79-81% from the button, 72-75% from the cutoff,
      65-68% from the hijack and 58-62% from earlier seats (79% over the three late seats in every round from 7 to 11).
      Size moves that little (button: 77 / 79 / 81 / 83% at 2.5x / 2.7x / 3x / 3.5x), so the size stays 3x.
    - Our own big-blind 3-bets against small blind, button and cutoff opens (13,744; S005/S006 chose the top 21% by the
      Chen rank) earned +0.48 to +0.81 a hand at 25-40 bb and +0.30 to +0.39 at 40 bb+ in every deep-rank band under the
      top 6%, the bottom 60% of the deep ranking included (1,645 hands). Against the hijack +0.20 to +0.56 and +0.06 to
      +0.24; against earlier seats the bands under the top 18% made -0.13 to +0.10 and -0.02 to +0.07.
    - Teams that 3-bet half or more of their big blinds (15 team-rounds, six of round 11's 15 best) 3-bet 78-87% against
      these three seats and average +0.13 / +0.19 / +0.27 points per spot against cutoff / button / small blind at
      25-40 bb and +0.03 / +0.12 / +0.14 at 40 bb+. The 15 best 3-bet 48-54% for -0.08 / +0.03 / +0.07 and -0.03 /
      +0.03 / +0.07; we (21%) made -0.21 / -0.15 / -0.15 and -0.10 / -0.06 / -0.06. The hands between the 15 best
      teams' 50% and those teams' 80% earned +0.5 to +0.7 each at 25-40 bb and +0.15 to +0.29 at 40 bb+; against the
      hijack the band from 32% to 56% earned +0.10 / -0.04, against earlier seats the band from 28% to 50% -0.03.
    - 3-4 alive, big blind: the 15 best 3-bet 47-55% for -0.03 to +0.08 a spot against button and small blind (cutoff
      -0.11), we 25-27% for -0.06 to -0.22 (cutoff -0.27); the band between earned +0.4 to +1.2 (cutoff +0.23).
    - Small blind: the 15 best 3-bet 33% against the button and 32% against the cutoff (15-19% against the hijack
      and earlier), we 17%; the band between earned +0.34 / +0.25 (button) and +0.31 / +0.20 (cutoff), and the next one
      up to 52-55% against the button +0.49 / +0.43. Beyond 32% against the cutoff: -0.09 / +0.01. With 3 alive they
      3-bet 42%, with 4 alive 33-34% (we 18%); the band between earned +0.24 and +0.09 to +0.40.
    Flat calls stay out: above 25 bb they lost 0.08-0.22 points to a fold for us and made +0.02 to +0.04 for the 15 best.
    Thirteen of 103 teams fold under half the time to these 3-bets (nine of them 26%), so the range is scaled to nothing
    against an opener seen to do that, and down against openers seen to open under 18% of their chances. The fold
    estimate starts at PRIOR_F3 (0.68 since the S012 priors, weight 8): one re-raise answered without a fold leaves
    the whole range, two leave 44% of it, three nothing (with the old prior of 0.61, which this rule was first
    tested with: 42% after one, nothing after two). Against the 26%-folders that is the Bayes answer too: after one
    non-fold an opener is still a normal folder two times in three."""
    if eff_bb <= 25 or alive < 3:
        return 0.0
    nf, raised = 0, False
    for e in state.history:
        kind = e.kind
        if kind == "call":
            return 0.0
        if kind == "raise":
            raised = True
        elif kind == "fold" and not raised:
            nf += 1
    op = next((s for s in state.seats if s.seat == opener), None)
    if op is None or op.status != "active" or min(mine, op.stack + op.bet) <= 25 * bb:
        return 0.0
    ob = alive - 1 - nf
    if big:
        if alive >= 5:
            w = 0.85 if ob <= 1 else 0.80 if ob <= 3 else (0.40 if eff_bb < 40 else 0.32) if ob == 4 else 0.0
        else:
            w = 0.60 if ob <= 2 else 0.50
    elif alive >= 5:
        w = 0.50 if ob == 2 else 0.32 if ob == 3 else 0.0
    else:
        w = 0.36 if alive == 3 else 0.30
    return w * min(1.0, open_rate / 0.18) * max(0.0, min(1.0, (f3 - 0.50) / 0.10))


# ---- S012 wildcard: one rare line the base never takes. It is deterministic (no RNG, no state); where the line
# is taken only part of the time, the cards and the hand number pick the hands through wild().
# TRAP (limp, then get all the chips in). Rounds 9-11: the first-in limps of the one top team that limps ("Poker is
# all you need", second over the three rounds; shown hands AA/KK/QQ/JJ/TT) were raised 75-78% of the time at every stack
# depth, and at 15 bb or less a shove followed 49% of them. In the cells of this rule (non-blind seat, 2-4 players
# behind, 3-6 alive) their limps made +2.35 +/- 0.29 points a hand at 6-15 bb (n = 541) and +2.20 +/- 0.24 at 15-25 bb
# (n = 470), and as much with our bot not among the players behind them (+2.13 and +2.28), so it is not our own leak.
# The hands this rule limps made, in our real play of rounds 6-9 and 11 (a shove at 15 bb or less, a small raise
# above), +1.26 +/- 0.03 (n = 15,425) and +1.60 +/- 0.05 (n = 12,312): the limp reaches a showdown 59-68% of the time,
# the shove 27-29%. Their line after the limp: call a shove 80% (+3.3 points), shove over a small raise (+1.7 to
# +2.7), unraised +1.0 to +1.6. At 25-40 bb the two lines are equal (+1.73 +/- 0.30 against +1.67) and with 7-8 alive
# the limp is not better (+0.70 against +0.69). Exact ICM asks for a pot share of 0.44-0.48 to call a shove after the
# limp, bubble included (half of all-ins split the boards); the range has 0.55-0.79 against the top 30-100% of hands.
# Local, per trap hand against the base's shove or raise, four mixes: +1.36 +/- 0.40 and +0.95 +/- 0.45 points (the
# local opponents raise our limp 83-97% of the time, more than the field).
TRAP_RANK = 0.93      # Top 7% by all-in rank at 6-15 bb (AA-JJ, most TT, the best ace-high hands): every such hand.
TRAP_RANK_25 = 0.95   # Top 5% at 15-25 bb (AA-QQ, most JJ), and only TRAP_PCT_25 of those hands: the gain there is
TRAP_PCT_25 = 50      # +0.60 +/- 0.24 a hand (+0.36 +/- 0.31 with 5-6 alive) against +1.08 +/- 0.29 at 6-15 bb.
# The candidate's second line, a pot-size river "lock bet" with a straight or better on one board and no pair on the
# other, is not merged: the S012 one-board bets in decide_postflop already bet that class for 0.75 pot when checked
# to, into a checked-through turn or behind our own turn bet, and the one spot they leave out (a lead into the turn
# bettor) is where the field folds 19-22% and raises 16-18% (rounds 9-11).


def wild(state, salt):
    """0-99 from our cards, the hand number and `salt`: the same answer every time it is asked within one hand."""
    return crc32(("%s%d%s" % ("".join(sorted(state.cards)), state.hand_number, salt)).encode()) % 100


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
    k = behind(state)
    alive = sum(1 for s in state.seats if s.status != "busted")
    # S008: at 25 bb+ (3+ alive) rank hands by the deep-stack score; below that the Chen-style percentile stays
    # (all-in calls and first-in shoves use the all-in table's rank instead, further down).
    pct = deep_percentile(state.cards) if eff_bb >= 25 and alive >= 3 else percentile(state.cards)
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
            # S007 (rounds 7-8): back to 0.60 / 0.75. The band the 0.66 / 0.82 widening added was 3,574 opens per 10,000
            # tables at -0.21 bb each (-0.16 with 7-8 alive, -0.32 with 5-6 alive), -0.03 points per table.
            frac *= 0.60 if alive >= 7 else 0.75
        jam_zone = JAM_LATE if k <= 2 else JAM_EARLY  # Field calls ~20-30% of 8-25 BB shoves.
        if k == 1 and alive > 2 and limpers == 0 and (eff_bb <= jam_zone or eff_bb >= 25):
            # S006 wildcard: folded to us in the small blind, attack almost always. The big blind folds 58-68% to a raise
            # and 77-80% to a shove; our small-blind opens earned +0.26 bb in round 6 while a fold costs 0.5 bb.
            # S008 (rounds 7-8): the weakest opened hands (0.28-0.40) made -0.12 to -0.16 bb at 25 bb+ with 5+ alive
            # (fold -0.5: keep 88%), but -0.45 to -0.52 at 15-25 bb (equal to folding), so 15-25 bb goes back to 72%.
            frac = max(frac, 0.88)
        frac0 = frac  # Before the caps below: the S008 adaptive multiplier was measured against this range.
        if (limpers == 0 and 2 <= k <= 4 and 3 <= alive <= 6 and 6 < eff_bb <= 25 and len(others) == k
                and state.can("call")):
            # S012 trap (numbers above TRAP_RANK): limp the top hands from a non-blind seat; the continuation is in
            # the facing-a-raise branch below. len(others) == k: nobody is all-in from a blind.
            rk = pf_row(state.cards)[7]
            if rk >= TRAP_RANK if eff_bb <= 15 else (rk >= TRAP_RANK_25 and wild(state, "t") < TRAP_PCT_25):
                return Action.call()
        if alive >= 3 and k >= 2 and jam_zone < eff_bb < 40:
            if eff_bb < 25:  # The button's zero crossing is 0.80 at 15-20 bb and 0.70-0.75 at 20-25 bb.
                frac = min(frac, OPEN_15_BTN20 if k == 2 and eff_bb >= 20 else OPEN_15.get(k, 0.09))
            elif alive >= 5 and k >= 3:
                frac = min(frac, OPEN_25.get(k, 0.07))
        sh_cap = None
        if alive <= 4 and k >= 2:  # S008 short-handed: cutoff and button ranges (numbers in sh_open_cap).
            sh_cap = sh_open_cap(alive, k, eff_bb, alive == sum(1 for p in state.config.payouts if p > 0) + 1,
                                 mine > max(others, default=0))
            if sh_cap is not None:
                frac = min(frac, sh_cap)
        if eff_bb <= jam_zone:
            # Tighten against players behind who call shoves often, widen against folders.
            acted = {e.seat for e in state.history if e.kind in ("fold", "check", "call", "raise")}
            waiting = [s.seat for s in state.seats if s.seat != state.seat
                       and s.status == "active" and s.seat not in acted]
            cjf = 1.0
            if waiting:
                cj = sum(rate(seat_stat(m, s)[7], seat_stat(m, s)[6], PRIOR_CALLJAM)
                         for s in waiting) / len(waiting)
                cjf = max(0.6, min(1.3, PRIOR_CALLJAM / max(0.05, cj)))
                frac *= cjf
            width = min(0.95, frac * (1 + (jam_zone - eff_bb) / 12))
            if eff_bb <= 6:
                # S006 wildcard: never get blinded out. Shoves at 6 bb or less earned +0.46 to +0.64 bb from every seat
                # in round 6, and one bust in five is a stack that was blinded down without acting.
                width = max(width, 0.70)
            if limpers == 0 and k >= 1:
                # S008: unopened pots use the widths measured in points (SHOVE_PTS), scaled by the callers behind.
                # This replaces the S007 width and the S006 floor of 0.70 at 6 bb, whose lowest bands lost points.
                width = min(1.0, chart(SHOVE_PTS, eff_bb, 1 if alive <= 2 else k) * cjf)
                if eff_bb <= 3:
                    width = max(width, 0.60)  # About to be blinded out: under 3 bb the bands down to 0.4 break even.
                if alive == 2 and waiting:
                    # S012 heads-up: the best response to this big blind's call frequency (solver table) instead of
                    # 100% x the table-wide call counter. At the field's call rate it is 100% up to 10 bb, 95% at 12 bb
                    # and 79% at 15 bb; against a seat calling like the 15 best teams 86% at 4-6 bb, 78% at 8-10 bb
                    # and 67% at 12-15 bb, where shoving everything gives up 0.02-0.06 bb a hand.
                    width = hu_br(HU_SHOVE_BR, eff_bb, hu_call_rate(seat_stat(m, waiting[0]), eff_bb))
            if sh_cap is not None:
                # S008 short-handed: covered on the bubble, the cutoff and button shove no wider than the capped range
                # gave in the tested candidate (cutoff about 9-13% at 8-15 bb and 25-30% under 8 bb, button 27-43% at
                # 8-15 bb); numbers in sh_open_cap. This also overrides the 3 bb floor above in that one spot.
                capw = sh_cap * cjf * (1 + (jam_zone - eff_bb) / 12)
                if k == 3 and eff_bb <= 8:
                    capw = 0.30 if eff_bb <= 6 else min(capw, 0.30)
                width = min(width, capw)
            # S008: shove order from the all-in table (pot share when called) instead of the Chen percentile. Shoves
            # that the table ranked below the width but Chen ranked above it lost 0.12 points each in rounds 7-8.
            row = pf_row(state.cards)
            go = row[7] >= 1 - width
            if (limpers == 0 and k >= 1 and eff_bb > 6 and len(others) == k and icm_exact(state, alive)
                    and state.can("raise")):  # len(others) == k: nobody is all-in from a blind.
                # S009: exact tournament equity of the shove against the fold (shove_gain), on top of the width.
                # Our own shoves in rounds 6-8 with 3-6 alive (148,000) realized what it predicts. Inside the width with
                # a predicted loss over 0.25 points they lost 0.25 +/- 0.06 per shove against a fold (n = 10,637;
                # -0.21 / -0.29 / -0.25 in rounds 6 / 7 / 8; 62% of them on the bubble); with a smaller predicted loss
                # they broke even (+0.04 +/- 0.04, n = 11,855). Outside the width at 10 bb+ a predicted gain earned
                # +0.26 +/- 0.05 (n = 2,347) and the rest lost 0.20 +/- 0.04 (n = 19,955). At 6 bb or less the
                # prediction fails (vetoed shoves earned +0.21 +/- 0.25): a fold there is a step toward being blinded
                # out, so the width alone decides.
                gain = shove_gain(state, m, my, row, waiting, bb)
                if gain < -0.25:
                    go = False
                elif gain > 0 and eff_bb >= 10 and row[7] >= 1 - 2 * width:
                    go = True
            if go:
                return jam()
        elif (alive == 2 and k == 1 and not limpers and eff_bb <= HU_JAM_MAX and state.can("raise")
              and (hu := hu_open(seat_stat(m, next((s.seat for s in state.seats if s.seat != state.seat
                                                     and s.status == "active"), -1)), pf_row(state.cards), eff_bb))):
            # S012 heads-up small blind at 15-21 bb, hand under the top 22%: shove or fold when that beats the small
            # raise against this big blind (numbers at HU_JAM_MAX). At the field's rates: shove the 28-78th
            # percentile, fold below; against a big blind that folds to small raises the S011 raise stays.
            # Verifier fix: with small blind == big blind the small blind has a free check and no fold is offered.
            return jam() if hu > 0 else fold_or_check(state)
        elif pct >= 1 - (frac if alive <= 2 or not k or limpers or pct >= 1 - 0.45 * frac0 or pct < 1 - 1.25 * frac0
                         else min(frac if frac < frac0 else 0.97, frac0 * steal_adjust(state, m, k, bb, alive))):
            # S008 adaptive: steal_adjust is only computed when it can decide; a capped range is never widened by it.
            size = 3.0 if k == 1 and alive > 2 else 2.2  # SB vs BB: the BB folds 68% to 3x, 58% to 2.5x.
            return raise_to(state, int(bb * (size + max(0, limpers)))) or call_or_check(state)
        if state.can("check"):
            return Action.check()
        return Action.fold()  # Never limp: open-limping is the strongest marker of losing bots (rho -0.65).

    # Facing a raise (or a shove).
    for e in state.history:
        if e.kind == "raise":
            break
        if e.kind == "call" and e.seat == state.seat:
            # S012 trap: we limped (the only limp this bot ever makes with chips behind) and were raised. All in:
            # a call when the raise is a shove, a shove over a small raise.
            return jam()
    # S007 fix: the engine reports to_call even when it exceeds our stack, so price the call on the chips we can
    # actually put in and win (short stacks were folding calls at 5:1 and better).
    cost = min(to_call, my.stack)
    win = my.bet + sum(min(s.bet, my.bet + cost) for s in state.seats if s.seat != state.seat)
    odds = cost / max(1, win + cost)
    raise_seats = [e.seat for e in state.history if e.kind == "raise"]
    raisers = len(set(raise_seats))
    top = max((s for s in state.seats if s.seat != state.seat), key=lambda s: s.bet)
    last = raise_seats[-1] if raise_seats else top.seat
    their = [s for s in raise_seats if s != state.seat]
    opener = their[0] if their else last  # S007 fix: never read our own open rate as the opener's.
    so, sl = seat_stat(m, opener), seat_stat(m, last)
    open_rate = rate(so[1], so[0], PRIOR_OPEN[bk])
    defend = (0.12 + 1.1 * odds) / (1 + 0.15 * k) / (1 + 0.5 * max(0, raisers - 1))
    defend = min(defend, max(0.12, 1.4 * open_rate))  # Don't over-defend vs tight openers.
    committed = to_call >= 0.5 * mine
    shover = next((s for s in state.seats if s.seat == last), None)
    exact = over = False  # S009: the call was priced by exact ICM / is a call above the cap.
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
        # S008: all-in calls are ranked by the all-in table instead of the Chen percentile.
        row = pf_row(state.cards)
        pct = row[7]
        # Floor and cap by chips at risk and what we have in the pot, measured in points (CALL_PTS). They replace the
        # S005 caps and floors computed above (the shover's observed rates still place the call between the two).
        sit = ("HU" if bk == "HU" else "re" if state.seat in raise_seats else "BB" if my.bet >= bb
               else "SB" if my.bet > 0 else "cold")
        lo, cap = CALL_PTS[sit][0 if risk_bb < 6 else 1 if risk_bb < 10 else 2 if risk_bb < 15 else 3 if risk_bb < 25 else 4]
        if risk_bb >= 40:
            # S005: calls of 40 bb+ lost 2.77 bb each. S012 priors: after our own open, the top 1.5% only (RE_40).
            lo = cap = 0.04 if bk == "HU" else RE_40 if sit == "re" else 0.025
        if sit == "HU" and len(raise_seats) == 1 and my.bet + cost <= 25 * bb:
            # S012 heads-up big blind against a first-in shove: call at least the best response to this seat's shove
            # frequency, taken as equilibrium x its own ratio of shoves made to shoves expected (counters 22, 23
            # without this hand's shove; the field's ratio of 0.9 until it has shown more). Equilibrium calls 99 /
            # 91 / 77 / 67 / 54 / 45% at 3 / 4 / 5 / 6 / 8 / 10 bb and the 15 best teams 87 / 77 / 66 / 56 / 48 / 39%;
            # S011's floors (70% under 7 bb, 45% at 7-11 bb) stay as the minimum, so this adds calls at 2-4 and 7-9 bb
            # against an unknown seat and wider calls against a seat that shoves more than equilibrium. Our own calls
            # in rounds 7-11 against a fold (-1 bb): at 2-3.5 bb every rank band from the 20th percentile up made
            # -0.67 to +0.24 bb (we folded 2,500 such hands); at 7-9 bb the 50-60th percentile made +0.46 (156 calls,
            # 644 folds) and the 40-50th -1.22 (68). At 12 bb+ the field shoves under half the equilibrium frequency
            # with hands no stronger (the best teams' calls at 13-25 bb earn +2.8 to +3.2 bb each). S011's floors stay as
            # the minimum there too, and the solver value still lifts the cap: an unknown shover is called 26.5 / 25.0 /
            # 23.7% at 16 / 17 / 18 bb where S011 called 22%.
            sbb = (my.bet + cost) / bb
            fq = hu_lin(HU_EQ_SHOVE, sbb)
            seen = (m["p"].get("h") or 0) if m["p"] else 0  # This hand's raise is already in the counters.
            lam = ((sl[22] - (seen > 0) + HU_WF * HU_LAM)
                   / (max(0, sl[23] - (int(16 * fq + 0.5) if seen else 0)) / 16.0 + HU_WF))
            hx = hu_br(HU_CALL_BR, sbb, min(1.0, lam * fq))
            lo, cap = max(lo, hx), max(cap, hx)
        # S008 adaptive, on the shover's record before this hand: (shoves + 0.44) / (first actions + 8); field mean 5.5%.
        # r7+r8, chip return of OUR CALL itself per chip risked. Risk 8-25 bb with a top 10-20% hand: -2% against a seat
        # with under 3% in 25+ hands (n=2,497), +4% against the middle (n=2,307), +12% against 8%+ (n=1,069); a top-10%
        # hand returned +39 to +44% against all three. Risk under 8 bb with a hand below the top 35%: -7% / 0% / +13%.
        # Merged on the CALL_PTS floor and cap: a rare shover lowers the cap, a frequent one raises it (under 25 bb).
        cur = 1 if m["p"] and m["p"].get("j") == str(last) else 0  # This hand's shove is already in the counters.
        jr = (sl[5] - cur + 0.47) / (sl[4] - cur + 8.0)  # S012 priors: the field mean is 5.9% in rounds 9-11 (was 5.5%).
        if sl[4] - cur >= 25 and jr < 0.03:
            if bk != "HU" and cap > 0.10:  # S011: never cut the top 10% of hands (the cut folded KK and QQ to a tight shover).
                cap *= 0.6 if risk_bb >= 8 else 0.8
                lo = min(lo, cap)
        elif jr >= 0.08 and risk_bb < 25:
            cap = min(1.0, cap * min(2.0, jr / 0.08))
            if risk_bb < 8 and bk != "HU":
                lo = max(lo, min(cap, 0.50, 0.38 + 2 * (jr - 0.08)))
        defend = min(cap, max(lo, min(0.85, max(width * (0.6 + 1.2 * odds), 2 * odds - 0.8))))
        if risk_bb < 25 and shover is not None:
            # Widen up to the cap when our pot share against the shover's likely range (field jam frequency for that
            # stack and seat, scaled by this seat's own habit) beats the price plus the ICM premium (STRATEGY.md 3.2)
            # and 0.03 for model error. Only under 25 bb: calls of 25 bb+ lost in round 6.
            jammed = shover.status == "all_in"
            sh_total = shover.stack + shover.bet
            rest = max((s.stack + s.bet for s in state.seats
                        if s.seat != last and s.status in ("active", "all_in")), default=sh_total)
            width = chart(JAM_WIDTH, min(sh_total, rest) / bb, jam_behind(state, last))
            if len(raise_seats) >= 2:
                width *= 0.5  # A shove over a raise is a tighter range.
            elif not jammed:
                width = max(width, open_rate)  # An ordinary open that happens to commit us.
            # This seat's habit, without the shove we are facing now.
            habit = rate(max(0, sl[5] - 1), max(0, sl[4] - 1), PRIOR_SHOVE[bk]) / PRIOR_SHOVE[bk]
            share = pf_share(row, max(0.04, width * max(0.8, min(2.0, habit))))
            n_in = sum(1 for s in state.seats if s.seat != state.seat
                       and (s.status == "all_in" or (s.status == "active" and s.bet >= high_bet)))
            if n_in > 1:
                share = share ** (1 + 0.6 * (n_in - 1))
            left = alive - len(state.config.payouts)
            prem = 0.0 if alive <= 2 else 0.045 if left <= 0 else 0.10 if left == 1 else 0.07 if left == 2 else 0.03
            if (jammed and icm_exact(state, alive) and not any(e.kind == "call" for e in state.history)
                    and all(s == state.seat or s == last for s in raise_seats)):
                # S009: with 3-6 alive and nobody else in the pot, the exact tournament equity of the call against
                # the fold (call_gain) replaces the fixed premium, the 0.03 margin and the bubble multiplier below.
                # Our calls in rounds 6-8, in points against a fold: between floor and cap, calls this approves and the
                # premium rule refused earned +0.81 +/- 0.17 (n = 1,059; +0.62 / +1.12 / +0.68 by round), and the
                # table's share was 0.02-0.11 below the realized share in 11 of 12 cells at 6 bb+, so no margin. Above
                # the cap with chips already in the pot, a predicted gain of 0.5+ earned +0.82 +/- 0.20 (n = 509;
                # +0.69 / +1.04 / +0.61 by round; cold calls -0.15 +/- 0.36, so they stay capped). On the bubble the
                # calls the 0.75 multiplier removed earned +0.74 +/- 0.29 (n = 596).
                exact = True
                gain = call_gain(state, my, shover, share)
                if gain >= 0:
                    defend = cap
                over = gain >= 0.5 and my.bet > 0
            elif share >= odds + prem * min(1.0, cost / max(1, my.stack)) + 0.03:
                defend = cap
        if risk_bb < 8:
            # S007: a small call at a great price needs little equity (the worst hand has 21% against a top-6% range).
            if odds <= 0.18:
                defend = 1.0
            elif odds <= 0.24:
                defend = max(defend, 0.85)
            elif odds <= 0.30:
                defend = max(defend, 0.55)
        if state.players_remaining == len(state.config.payouts) + 1 and not exact:
            shortest = min(s.stack + s.bet for s in state.seats if s.status != "busted")
            if mine > shortest:  # Money bubble: let the short stack bust first.
                defend *= 0.75
        if alive <= 4 and risk_bb < 25:
            # S008 short-handed call floors (rounds 7-8, bb per call by hand band; a fold is -1 bb in the big blind).
            # Merged under the all-in table: each floor is a share of the table's rank and never goes above the cap
            # measured in points (CALL_PTS), so it binds under 6 bb, heads-up up to 15 bb and in the big blind at 6-10 bb.
            opened = state.seat in raise_seats
            reshoved = len(raise_seats) == 2 and raise_seats[0] == state.seat  # Our open, one re-raise.
            bubble = alive == sum(1 for p in state.config.payouts if p > 0) + 1  # Every measured table paid 50/30/20.
            fl = 0.0
            if bk == "HU":
                if opened:
                    if reshoved:
                        # Our open re-shoved heads-up: we folded 86% at a 44% price (field 78%). Our 90-95th percentile
                        # calls made +3.2 bb with a 0.57 pot share, as against first-in shoves (0.59), where the
                        # 60-80th percentile had 0.49-0.53. Top-15 big blinds re-shove 49-56%, the rest 20-25%.
                        fl = 0.40 if odds <= 0.45 else 0.30
                else:
                    # Top-15 teams call 69 / 38 / 26% under 6 / 6-12 / 12-25 bb, we 32 / 22 / 17%. Our calls with the
                    # 50-60th percentile: -0.33 bb under 6 bb; 60-70th: +0.18 bb at 6-12 bb; 80-90th: +0.59 at 12+.
                    fl = 0.70 if risk_bb < 6 else 0.45 if risk_bb < 12 else 0.30
            elif opened:
                if reshoved and alive == 3 and not bubble and shover is not None and shover.status == "all_in":
                    # Three alive, our open re-shoved: calls with the 85-95th percentile made +0.7 bb (fold -2.2).
                    fl = 0.15 if odds > 0.42 else 0.22 if odds > 0.38 else 0.30 if odds > 0.34 else 0.40
            elif raisers == 1 and my.bet >= bb:
                if risk_bb < 6:
                    # Big blind against a short shove: top-15 teams call 55% (3 alive) and 41% (4 alive), we 39 / 31%.
                    # Our loosest calls (60-70th percentile with 3 alive, 70-80th with 4): -40 / -42 points per 100
                    # against -92 / -128 for a fold.
                    fl = 0.55 if alive == 3 and not bubble else 0.50
                elif risk_bb < 12 and alive == 3 and not bubble:
                    fl = 0.38  # 60-80th percentile calls at 6-12 bb: +0.2 to +0.5 bb, +16 points per 100.
            if fl > defend:
                defend = max(defend, min(fl, cap))
        reraise = defend * 0.4
    else:
        reraise = defend * 0.3
        f3 = PRIOR_F3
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
            if f3 >= 0.45 and high_bet <= 3.5 * bb:
                # S008 (rounds 7-8): the field folds 77-79% to our big-blind 3-bets. In the band this floor adds, the
                # 3-bets we did make earned +1.54 / +1.49 / +1.15 bb at 25 bb or less / 25-40 / 40+ (5+ alive; +1.86 with
                # 3-4 alive) where calls made -0.91 / -1.41 / -1.49 and a fold costs 1. Not against openers who do not fold.
                # Scaled down against openers seen to open under 18% of their chances (field average 25%).
                reraise = max(reraise, (0.38 if eff_bb <= 25 else 0.28 if eff_bb < 40 else 0.24 if alive >= 5 else 0.26)
                              * min(1.0, open_rate / 0.18))
                reraise = max(reraise, blind_3bet_wide(state, True, opener, mine, bb, alive, eff_bb, open_rate, f3))
            defend = max(defend, reraise)
        elif raisers == 1 and 0 < my.bet < bb and bk != "HU" and f3 >= 0.45 and high_bet <= 3.5 * bb:
            # S008: small-blind 3-bets in the band this floor adds earned +1.49 / +1.39 / +0.50 bb at 25 bb or less /
            # 25-40 / 40+ (fold -0.5; the field folds 73-78% to them). At 40 bb+ only with 5+ alive.
            reraise = max(reraise, (0.32 if eff_bb <= 25 else 0.24 if eff_bb < 40 else 0.19 if alive >= 5 else 0.0)
                          * min(1.0, open_rate / 0.18))
            reraise = max(reraise, blind_3bet_wide(state, False, opener, mine, bb, alive, eff_bb, open_rate, f3))
            defend = max(defend, reraise)
        reraise = min(reraise, defend)
        if bk == "HU":  # Winners 3-bet 37% and fold only 45% heads-up; we folded 63%.
            defend = max(defend, 0.55)
            reraise = max(reraise, 0.30)
        if raisers == 1 and eff_bb <= 25 and not any(e.kind == "call" for e in state.history):
            # S008: re-shove a single open far wider from the blinds and heads-up. Rounds 7-8 in points, re-shove
            # against fold at 25 bb or less, hands S005 re-shoved against any opener: big blind +0.5 to +1.8 per hand
            # in every rank band above 0.40 (a fold costs 0.6), small blind +0.7 to +2.0 above 0.72, heads-up +0.9 to
            # +1.7 in every band; a flat call was worth -0.2 to +0.2. Not against a committed or sticky opener.
            op = next((s for s in state.seats if s.seat == opener), None)
            if op is not None and op.stack >= 2.5 * op.bet and rate(so[3], so[2], PRIOR_F3) >= 0.5:
                reraise = max(reraise, 0.60 if bk == "HU" else 0.45 if my.bet >= bb else 0.30 if my.bet > 0 else 0.0)
                defend = max(defend, reraise)
        if alive <= 4 and raisers == 1 and high_bet <= 3.2 * bb and rate(so[3], so[2], PRIOR_F3) >= 0.45:
            # S008 short-handed re-raises over one open (not against openers seen calling re-raises). Rounds 7-8: openers
            # fold 67-70% to a re-shove at 8-15 bb and 84-87% at 15-25 bb. Our re-shoves made +0.8 to +2.1 bb in every
            # band down to the 60th percentile (heads-up, 3 and 4 alive) while big-blind calls made -0.5 to -1.4 bb.
            # Top-15 big blinds re-raise 64% heads-up at 8-25 bb, 53-59% with 3 alive, 42-50% with 4; we 30%. Small
            # blind with 3 alive: top 15 42-45%, we 24-27% for +1.3 to +2.4 bb.
            sh = 0.0
            if my.bet >= bb:
                sh = ((0.50, 0.45, 0.40) if eff_bb <= 25 else (0.36, 0.34, 0.34))[alive - 2]
            elif k == 1 and alive == 3 and eff_bb <= 25:
                sh = 0.36
            if sh > reraise:
                reraise = sh
                defend = max(defend, reraise)
        if (bk == "HU" and raisers == 1 and state.seat not in raise_seats and eff_bb <= HU_RESHOVE_MAX
                and high_bet <= 3.0 * bb and state.can("raise")):
            # S012 heads-up big blind against one small raise: re-shove when it beats a fold by HU_RESHOVE bb, from
            # the opener's fold rate (this seat's own record on the field's 62% under 13 bb and 76% at 13-25 bb, prior
            # weight 4: 46% of these spots are against teams that fold 90% and 11% against teams that fold under
            # half) and our pot share against the hands it calls with (numbers at HU_RESHOVE). At the field's fold
            # rates that is every hand up to 22 bb; after one call of a re-raise only the hands that hold up.
            op = next((s for s in state.seats if s.seat == opener), None)
            if op is not None and op.stack >= 2.5 * op.bet:
                fo = (so[3] + 4.0 * (0.62 if eff_bb < 13 else 0.76)) / (so[2] + 4.0)
                share = pf_share(pf_row(state.cards), max(0.06, min(0.30, 0.5 * (1.0 - fo))))
                if fo * high_bet / bb + (1.0 - fo) * eff_bb * (2.0 * share - 1.0) + 1.0 >= HU_RESHOVE:
                    return jam()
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
    # S008 (rounds 7-8): big-blind calls above 25 bb with 5+ alive made -1.37 +/- 0.08 bb (11,843 hands; fold -1), and
    # above 15 bb with 3-4 alive -0.94 bb but -0.67 points of equity against -0.43 for folding. They held up only at
    # 25 bb or less with 5+ alive (-0.95) and at 15 bb or less with 3-4 alive (-0.23), so they stay there.
    # S007 (rounds 7-8 verdict): none at all with 5+ alive. Those calls lost 0.24 to 0.51 bb against folding in every
    # hand band (9,300 calls per 10,000 tables); at 25 bb or less they were +0.04 bb in chips and worse in points.
    bb_call = (my.bet >= bb and raisers == 1 and to_call <= 1.7 * bb and alive <= 4 and eff_bb <= 15
               and not any(e.kind == "call" for e in state.history))
    can_flat = shove_call or alive <= 2 or (alive <= 4 and my.bet >= bb and eff_bb <= 15) or bb_call
    if alive == 4 and eff_bb > 15 and not shove_call:
        # S008: with 4 alive, big-blind calls lost 94 points per 100 at 15-25 bb and 81 at 25 bb+; folding lost 59 / 35.
        can_flat = False
    if (pct >= 1 - defend or over) and can_flat:
        return call_or_check(state)
    return fold_or_check(state)


def street_context(state):
    """(raises on the current street, an opponent checked this street, last preflop raiser's seat,
    raises on the previous street, that street's last raiser's seat)."""
    raises, checked, pfa, pre = 0, False, None, True
    prev, pagg, agg = 0, None, None
    for e in state.history:
        k = e.kind
        if k == "board":
            if e.amount == 1:
                prev, pagg = raises, agg
                pre, raises, checked, agg = False, 0, False, None
        elif k == "raise":
            raises += 1
            agg = e.seat
            if pre:
                pfa = e.seat
        elif k == "check" and e.seat != state.seat:
            checked = True
    return raises, checked, pfa, prev, pagg


def decide_postflop(state, m):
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
    raises, checked, pfa, prev, pagg = street_context(state)
    xthru = prev == 0  # S012: the previous street was checked through.
    # S008 thin-value class: a pair with the board's pair or better on one board and second pair+ on the other, or trips+ with a
    # pair. r6 checked these behind for 0.69 pot, r7/r8 bet them for 0.83 (river) and 0.88 (turn). The hands added here
    # (0.55/0.42 instead of 0.56/0.44) win 0.65-0.67 of the pot when checked behind on the river, as much as the old class did.
    thin = (hi >= 0.55 and lo >= 0.42) or (hi >= 0.86 and lo >= 0.32)
    # S008 adaptive, heads-up pots only: the other player's fold-to-bet (flop, turn+river) and bet frequency. Each prior is
    # moved by the other street's evidence (team-level correlation 0.70) because a seat faces only ~1.5 bets a street in
    # 40 hands. r7+r8, our heads-up flop bets by the caller's long-run flop fold rate (under 22% / 22-35 / 35-50 / 50%+):
    # folded 14.5% / 31% / 47% / 75% (a 0.7-pot bluff needs 41%). Our turn and river bets by the turn+river fold rate
    # (under 18% / 18-30 / 30-42 / 42%+): +13.7 / +10.7 / +9.5 / +8.8 bb per bet. Our calls by the bettor's bet frequency
    # (under 25% / 55%+): turn +2.2 / +4.8 bb per call, river +7.7 / +14.7.
    ffb, lfb, betf = P_FFB, P_LFB, P_BET
    if opponents == 1:
        v = seat_stat(m, next(s.seat for s in state.seats if s.seat != state.seat and s.status in ("active", "all_in")))
        f0, l0 = est(v, 12, P_FFB, W_FFB), est(v, 14, P_LFB, W_LFB)
        ffb = (v[13] + W_FFB * (P_FFB + 0.9 * (l0 - P_LFB))) / (v[12] + W_FFB)
        lfb = (v[15] + W_LFB * (P_LFB + 0.5 * (f0 - P_FFB))) / (v[14] + W_LFB)
        betf = est(v, 16, P_BET, W_BET)
    sticky = lfb < 0.22  # Rarely folds on the turn or river: bet thinner and bigger for value.
    if to_call == 0:
        if not state.can("raise"):
            return Action.check()
        size = 0.0
        if street == 3:
            # S008: 0.45 -> 0.40 heads-up. r7/r8 first to act as the caller: checks at 0.40-0.45 kept 0.00 pot (n=2,733),
            # bets at 0.45-0.50 kept 0.29 (n=2,274); as the raiser 0.21 against 0.41.
            if eq >= 0.62 or (eq >= 0.40 and opponents == 1):
                size = 0.75 if eq >= 0.8 else 0.66
                if ffb < 0.28 and eq >= 0.62:
                    size += 0.2  # S008 adaptive: flop callers who do not fold, bigger value.
            elif (opponents == 1 and ffb >= 0.28 and (pfa == state.seat or checked or ffb >= 0.50)
                  and int(pot * 0.7) <= (0.25 if ffb >= 0.50 else 0.15) * my.stack):
                # Heads-up flop stab: the field folds 43-53% to 0.6-1.0 pot (break-even 40-50%). S008 adaptive: none against
                # a seat expected to fold under 28% of flop bets, and from any spot against one expected to fold 50%+.
                size = 0.7
        elif monster or eq >= 0.8:
            size = 1.2 if sticky else 0.9  # River callers continue 54% vs a pot-size bet: size value up.
        elif strong2 or eq >= (0.66 if opponents == 1 else 0.72) or (sticky and eq >= 0.60):
            size = 0.8 if sticky else 0.6
        elif opponents == 1 and hi >= 0.86 and (checked or xthru or pagg == state.seat):
            # S012 one-board bets, heads-up (r3-r11). A checked-through showdown is usually one board each, so a fold wins
            # the half we would have lost, and trips+ on one board is beaten on both only 3-7% of the time when called:
            # what field bettors with trips+ and under second pair keep when called is flat in the bet size (0.59-0.65 of
            # the pot from under 0.4 to over 1 pot), so the size with the most folds wins. Field folds to a river bet of
            # 0.4-0.66 / 0.66-1 pot (r9-r11): 46-50% / 59% checked to after a checked-through turn, 41% / 53% when the
            # turn bettor checks the river, 36% / 48% after calling a turn bet; led into after a checked-through turn
            # 37-39% / 48%. Direct evidence, our r10 bot, which bet this class for half pot on every river: kept 0.70 of
            # the pot checked to (n=926 and 213) and 0.56 first to act (882), where our other rounds' checks kept 0.55-0.60
            # and 0.47-0.49. Turn: this class checked kept 0.56-0.63 checked to and 0.42-0.55 first to act. No lead into
            # the previous street's bettor (the field folds 19-22% and raises 16-18% there): check and call.
            size = 0.75
        elif opponents == 1 and thin and (checked or pfa == state.seat or sticky):
            # S005 thin value after a check: top-15 teams bet 51% of turns and 42% of rivers when checked to, we 23-25%.
            # S008: also first to act as the preflop raiser. r6-r8 at the 0.66 line, raiser first to act: bets kept 0.81 pot on
            # the turn and 0.63 on the river, checks just under it 0.48 and 0.52; this class checked first kept 0.37-0.39.
            # As the preflop caller the same line shows no gain (0.57 against 0.51), so the caller still checks
            # (S008 adaptive: except against a seat that rarely folds, and then for 0.66 pot).
            size = 0.66 if sticky else 0.5
        elif opponents == 1 and street == 5:
            # S012 river, one board only, checked to or leading into a checked-through turn (share of the pot kept).
            # Two pair / overpair TT+ with under second pair on the other board, bet for half pot by our r3, r4 and r10
            # bots: 0.68-0.78 checked to after a checked-through turn (n=885), 0.58-0.66 after a turn bet (1,801),
            # 0.47-0.68 leading into a checked-through turn (912); our r7-r11 checks kept 0.53-0.58, 0.50-0.60, 0.39-0.53.
            # Top pair or a pair with the board's pair, the part of the class our r3/r4 bots bet (better kickers and more
            # often a weak pair on the other board, so part of the gap is selection): 0.64-0.77 (n=145), 0.60-0.63 (424)
            # and 0.63-0.70 (136), against 0.49, 0.41-0.46 and 0.35-0.37 for those rounds' checks. Field bettors of
            # this class called at showdown keep 0.36-0.52 checked to and 0.26-0.37 leading, so with folds at
            # 0.8 of the field rate (what the r10 bets got) a half-pot bet makes 0.61-0.71 and 0.42-0.49 against 0.49-0.56
            # and 0.31-0.43 for our r7-r11 checks (which then fold to a bet 24-30% of the time). Not against a seat that
            # rarely folds: called, this class keeps less than a check. Second pair only checked to after a checked-through
            # turn (0.57 against 0.46). Not built: a weak pair or no pair as a bluff. The field folds 50% / 59% to 0.4-0.66
            # / 0.66-1 pot after two checks, but only 38-53% to our own bets there, and the check-back already keeps
            # 0.14-0.27 (no pair) and 0.35 (weak pair): no reliable gain.
            if hi >= 0.78:
                if checked or xthru:
                    size = 0.66
            elif not sticky and (checked or xthru) and (hi >= 0.55 or (hi >= 0.42 and checked and xthru)):
                size = 0.5
        elif (opponents == 1 and hi >= 0.55 and (hi >= 0.78 or not sticky)
              and (checked or xthru or (hi >= 0.78 and pagg == state.seat))):
            # S012 turn, one board only. Our r3/r4 bots bet these for 0.54 pot. Two pair / overpair TT+ kept 0.78-0.90
            # checked to after a checked-through flop (n=1,445), 0.71-0.75 when the flop bettor checks to us (1,029),
            # 0.79-0.80 checked to behind our own flop bet (1,314), 0.58-0.60 leading into a checked-through flop (1,586)
            # and 0.35-0.40 leading after our own flop bet (3,358); our r7-r11 checks kept 0.54, 0.52, 0.50, 0.42, 0.26.
            # Top pair or a pair with the board's pair: 0.77 (1,291), 0.61 (547), 0.75-0.79 (636) and 0.47-0.54 (1,209)
            # against 0.51-0.53, 0.41-0.48, 0.55-0.56 and 0.36 for the same rounds' checks (the bet hands had better
            # kickers and more often a weak pair on the other board: part of the gap is selection); leading after our own flop bet
            # shows no gain (0.14-0.26 against 0.13), so that one stays a check. Field folds to a half-pot turn bet
            # (r9-r11): 40% checked to after a checked-through flop, 46% when the flop bettor checks, 34% to a lead.
            size = 0.6
        if size:
            return raise_to(state, high_bet + max(bb, int(pot * size))) or Action.check()
        return Action.check()
    cost = min(to_call, my.stack)  # S007 fix: price the call on the chips we can actually put in.
    odds = cost / max(1, pot - (to_call - cost) + cost)
    bet_frac = cost / max(1, pot - to_call)
    if state.can("raise") and (monster or (eq >= (0.80 if opponents == 1 else 0.86) and lo >= 0.44)):
        return raise_to(state, high_bet + max(to_call, int((pot + to_call) * 0.8))) or Action.call()
    committing = to_call >= 0.35 * my.stack
    # S008 adaptive: more equity needed to call a seat that rarely bets (+0.06 at a 28% bet frequency), less against one
    # that bets most of the time (-0.03 at 50%+).
    shift = max(-0.03, min(0.06, 0.4 * (P_BET - betf)))
    # S012 multi-street plan: two mediocre boards (no top pair on either, a pair on both) pass the average-equity test and
    # then fold 37-56% of later streets. Our flop / turn calls of 0.33-0.66 pot with that class at a margin of 0.15-0.20
    # lost 0.54 / 0.49 points each against folding (n=2,149 / 1,540), 0.20-0.25 lost 0.13 / 0.27, 0.25+ broke even or
    # won; of 0.66 pot and more, -0.5 to -1.9. Top pair or better with nothing on the other board makes +0.06 to +1.2
    # at the same margins.
    soft = 0.10 if hi < 0.56 and lo >= 0.30 and bet_frac >= 0.33 else 0.0
    if raises >= 2 or (committing and alive >= 5 and odds > 0.25):
        # A postflop raise from this field is value (6-7% raise, 1% check-raise); early stack-offs need both boards.
        # S008: strong2 at any price and a straight+ on one board. r7/r8 field river callers in these spots: strong2 +19.9 bb
        # per call (n=3,813, 49% of the pot at a 29% price) and +27.6 against a raise; straight+ with a weak second board
        # +12.3 and +18.7. Our own r3/r4 calls on the flop/turn: strong2 +10 to +19 bb, straight+ +10. We folded 2,695 of these.
        # In tournament points (same callers against folding): strong2 +3.9 to +8.4 a call, straight+ +2.7 to +6.9, river trips +1.9.
        ok = monster or eq >= 0.80 or strong2 or hi >= 0.90 or (street == 5 and hi >= 0.86)
        if not ok and street == 5:
            # S012 (r7-r11 field river callers of a bet of 35%+ of their stack with 5+ alive, points per call against
            # folding): top pair + pair-with-board-pair +2.0 (n=1,579), that pair on both boards +0.7 (2,866), overpair
            # + second pair +1.1, two pair + nothing +0.4 / + weak pair +1.1 (not against pot-size bets: +0.08 / -0.05
            # there). Facing a raise the same classes make +0.5 to +1.7. Still folds (-0.4 to -1.2): one pair with less.
            ok = (lo >= 0.55 and hi >= 0.55) or (hi >= 0.70 and lo >= 0.42) or (hi >= 0.78 and bet_frac < 1.0)
    elif street == 5:
        if bet_frac >= 0.66:  # r1-r4: callers of 2/3 pot+ lost with two pair and worse; trips was break-even.
            # S008 (r7/r8 field callers of 2/3 pot+, bb per call): trips + nothing +4.0, two pair + second pair +3.7 to +5.9,
            # top pair + pair-with-board-pair +4.0; top pair or two pair with a dead second board stays a fold (-0.3 to -3.0).
            ok = hi >= 0.86 or (hi >= 0.78 and lo >= 0.42) or (hi >= 0.56 and lo >= 0.55)
            # S012 by class and line (r7-r11 field callers, points per call): two pair or an overpair TT+ with nothing or
            # a weak pair on the other board +0.30 / +0.39 at 0.66-1 pot (n=3,032; +0.08 / -0.05 at pot and over); a pair
            # with the board's pair on both boards +0.31 after a checked-through turn and +1.3 when the bettor had
            # called the turn, -0.10 against a bettor who also bet the turn (n=2,029).
            ok = ok or (hi >= 0.78 and bet_frac < 1.0) or (lo >= 0.55 and (xthru or pagg == state.seat))
        elif bet_frac >= 0.33:
            # S005: our river fold was 50% against 42% for the top 15. S008: a pair with the board's pair (0.55) also calls
            # unless the other board is a weak pair: r7/r8 field callers +2.2 bb (other board nothing), +5.1 / +6.5 (second
            # pair / 0.55 there), -0.3 with a weak pair; second pair on both +2.5. We folded 1,962 of these.
            # S012: the weak-pair exception does not hold after a checked-through turn (+0.26 points, n=2,710).
            ok = (hi >= 0.56 or lo >= 0.42 or (hi >= 0.55 and (lo < 0.30 or xthru))) and eq >= odds + 0.05 + shift
        else:
            ok = hi >= 0.56 or eq >= odds + 0.04 + shift
    elif street == 4:
        # S008 (r7/r8 turn calls against folding, heads-up): 2/3 pot+ with a margin of 0.10-0.20 lost 4.0 / 2.7 bb (n=1,265);
        # 0.33-0.66 pot with 0.10-0.15 lost 1.1 bb (n=1,389). Break-even at 0.20 and 0.15.
        ok = eq >= odds + (0.20 if bet_frac >= 0.66 else 0.15 if bet_frac >= 0.33 else 0.10) + soft + shift or hi >= 0.90
    else:
        # S008 (r7/r8 flop calls against folding, heads-up): 2/3 pot+ with a margin of 0.05-0.20 lost 2.9 bb (n=2,643);
        # 0.33-0.66 pot with 0.05-0.15 lost 0.8-0.9 bb (n=4,285). Smaller bets stay at 0.06 (+0.6 bb and up).
        ok = (eq >= odds + (0.20 if bet_frac >= 0.66 else 0.15 if bet_frac >= 0.33 else 0.06) + soft + shift
              or (eq >= odds and to_call <= bb) or hi >= 0.90)  # S011: never fold a made straight+ to one bet.
    if not ok and to_call >= my.stack and odds <= 0.25 and eq >= odds + 0.05:
        ok = True  # Short all-in call at a good price.
    return Action.call() if ok else fold_or_check(state)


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
    return decide_postflop(state, m)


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
            out = dump_memory(m, len(state.seats))
            if len(out) > 16000:
                out = b""
        except Exception:
            out = b""
        return action, out


# ---- packed preflop all-in table: 1755 classes x 7 bytes, from bot/preflop_eq.bin (tools/build_preflop.py).
# Layout and key: _pf_classes() / pf_row(). Keep it above the gc.freeze() below.
_PF_B64 = (
    "AFJNR0AvHR1mX1lTRzcjaF9bVUs8EmVfWlFDNCRoYVlUSDgoZ2BaVEc1J2piXFhNQRlnYFpURTMWZ2JdVko3G2dgWVJCMhtpY11W"
    "RjocZl5YU0MzGmhhWlRHNxFmXlpUSDQuaWNeV0g4JmlhW1NHOi5pYlxXTD4baGJbVUg1HGpjX1hLOSBoY11YSDQ0bGVfWUs/IWhh"
    "W1VJOS5sZF1WSjgkaGNbU0Q5LGxnYFpOPyBqYVpVRjYwa2JbU0Y2AFNPTEpBOQFXU1FORj8EWVZUUko/AVhWU1BJPANbWFVRSj4C"
    "VlJPTEM5AlhUUU5FOQNbVlVRTUMDWFRSTkY9BFpXU1BJPQBVUExJPzMBWVRQTEU9BVxXU09IOgJZVFBMQzoFXFZRTEM0AVZSTkpB"
    "NwJaVVBMQTcEXFZTTUQ7AVpVUk5COQVcVVFNRjsDWVNPSj00BFxUUUs+OApfV1ROQzcGXVZSSj82CF9YUk5FPwRbUU1JPTAJX1VR"
    "Sz8uC2NZVk9EOAdfVlFMQDURZFpVUEY2D2FUT0lALg5kWFJOQzIYZlpWU0k3EGVaVVBFOhhmW1dRSDkVZVdRTUU2HGhbV1FIOShr"
    "X1pWSzghaFpWUko7JGldWVROOSRpWlNPSDYobF1ZVVA+Nm9gW1dQRClsXVdTST0zbmBcWE0+Om5eV1NNP0pxYVpWTkdWdGVdWlVM"
    "TXNiW1ZRSlVzZFxYVE5PdGRbVlBKXHZpYVtSTFp6bmVeWFNreWtiXFRSb3psY15WUj9yYlxXSjtCcmVeWUs+A1lTT0xEOAheWlZS"
    "SkAIXllVU0lDCF9ZVVFLPwhgW1hWT0UCWlVRT0c+BV1XVFJJQgpfWVZRSUIIX1hTUEpACV9ZVFBJPgVbU0xHPzYFXlZRTUU+BV5W"
    "UktDOQlgWFRQRToNYVlWUUhDB1xUT0o+Mw1fV1JMQjgLYltVUkc8D2JZVE1FOhNkXFhSRz0HXlJOSUAzDWFWU05CNQ5jWFVRRjsS"
    "ZFlVUkc8DWNaVFBENwxhVVJNQzASZVtVUEg3G2dbVFFHNhlnW1ZRSDYbZ1xXU0k2F2VVUU1EMS9qW1dSSjwqa11ZVk09K2tcV1VL"
    "PCtrXllVSjoxbFxXVEo8JWxdWFNLPjlvX1lWUUY7cGBaVlBEOHBhXFhPQDtwX1hUTUQ9cmJbVlBCWnVkXFZSSVh0ZFxYU0padmVd"
    "WFRMV3dpXlZQTGh5bGRdVE5/fGxlXlVTcnxuZGBYUm58b2dhWFZ6e2leV0c3d3trY1xNPgZeVlFNRDoJYVhUUUpBDmNbWFVNQxFk"
    "XVpUSz4RZFxYVk1DB15WUEtDORFjWlRQSkEOY1tWU0o7GWRcVlNIPQ5kXVhTSkENYFZSTkQ6EGNZVE9FPxhmXVhSSDsZZlxYUEg+"
    "FWZdWVJHRAxiV1JOQzMOZFhUUEQ5FmZaVk9EORNlWlVRSDwVZ11ZUkk8EmVXUk5GNRdnV1NOSTkjaFlVUUc0LGpcV1BENR1pXFZS"
    "SjklaVlVUks6IWtbVFFJNjNtW1VSSjs3bVxYU0w9NW5eWVRKOC9tW1RPRTo0bltVUUo9RXJhWlVOQkNyYlxVTkFHc2FbVk1CRXFh"
    "WFRPQ011ZF1ZUkZNd2deW1VLXndlXVlTSWJ3Zl5XVExxempgWVFPdHtsYltVUIJ9b2VgWVh/f3JpYlxXan1wZl5VUpODb2NaTDqi"
    "g29jWks5C2BYUk1GPxBjWlRORjgXZl1ZUktBImdcVlFHPhhmXlhSSj8UZFhRS0I5IGhfWVNHPRlnXFVQRjopaV9aVUtFImlgXFdK"
    "QR9lWFJNPzMXZlpWUkU+H2ldVk9FOylrX1lWSTwaal9aVEg+GGZXUkxBLyhoWVNPSDcoa11XUEo6I2xeV1NLPzdsXFhUTD0iaFhT"
    "UEY3JGpaVVJJODduXVdTSTk9blxVUUo5N25eWFJNOzpuXFNPSDxTcFxVUUk+RHFfWFROP1hzYlxXUENRc2BZVUpBUHRhVU9IP1l2"
    "ZVxWUEVfd2VcWVRGbHlpYVpUTWF4Z19YUkVzemtgWVFThHxsYVpRTYp/cWZeVFGUgHJoYlhWiIByZl9XU76Ld2hbRziri3hpXEs9"
    "FGZaVU5EPiBoXVhRRz8nal5XUkc7ImtgWlJGPSFqYFxVS0QTZ1pUTT8xI2lbVU9FOShrXlhSRzkvbF9aVEk7MGxeV1BEOR9qWlRO"
    "RTQxbV5YUkk3Mm1dVlBENDNvYFpUSjlGcGFcV089MWxZUkxBMzhuXFZRSTU+b19aVE05PnFgW1ZNQEhxX1pVUEM2b15WUUs+QW9d"
    "VlJLPkhyYVlUTEBSdF9XUEc7S3RiXFhQQ192Y1hRST9ddmVcV1JJXXhlW1ZRR3t7aF9ZVE1yemhfV1JIa3xtYlpRToh+bmJaUEuL"
    "gHFmXVJNl4JzaGBXU4qBc2dgWFLllYByZEo32JJ9cWFJNiBrXlhSRj0+bl9YUUc/Pm5gWlRIOElxY1xVSj9EcmRfWEs/OW5fV1FF"
    "NDRvYFhRRTpAcmFbU0s6XHRjXFdMPDxzZF5ZUUE6cF9ZVEo3RHJfWVNJOU5zYV1VTzxVdmNcV00+WHVkXllMPkVxXFZQRzlMdGJb"
    "VEtBXXZiWVRNQ2B3ZF5YUUhed2ReWlBAYHZjV1FIPnB5Z1xTSUF6e2hgW1RJcXtqYFlPR317aV9ZU0yKgHBlW09Ji39xZV9TUo+C"
    "dmphWFeZhHZsZFtYlYN1aWBWT+mdiXtvVznrnYh8b1k4THFgWlRKOVJzYlxWSz1Fc2NdVks5UXZnYFlMPlp3aGJbTj5Rc2BXU0g4"
    "YHZlX1pNOl92Y11XTD1aeWdfW1NBc3poYltTQ2t4Y1hRSDlpd2NbVU9BgHxpYVxRQnl7Z2BcU0V2e2lhW1JFZXppXlVNQ3l7aWBY"
    "T0V9fWthWVBEi4BuY15YT4B/b2NcU0h3gHVpX1JPkYJ0aWFXTZuEd2piW1WlhnlvaF1WpIZ4amJWUe+lkoR7aDfupJOIgG88anlm"
    "X1lQN3l7aWFcUj13fGtkYVc3gX5sZ2RZQ4J9bWZhVzt+fGheWU46f35sY11UQIF/bmdiWEWPgW9nYllJioBsY1xTQIx9a15XU0ON"
    "gW5iXFdHnINyaGNbS5mDcWZeVkqWg3JnYFpIl4V6bmVbS6iGeW5nW1CwiHxxaV5Xwop/cmpcTrWLgXRsY1n0rp2TiHtQ8ayck4l6"
    "Toh+bGJcU0GBgG1kX1RDi4FxaGRaRKCBb2diWESUgnNpY1hCoIFxZF1VP56CcmZhV0amhHVpY1xOrYV1aWNcTa2GeG1lXVC6iH1y"
    "aV5UvYl/dGlgVL2Kf3VrYlfKjYJ2bmJVyYt/dm1lVPe2qKCck3X2tamhnJF2roV1amRaS6yGd2xmYE6vh3pwaWJYsIh6cGpjWLeJ"
    "fHFqYla8i4B3cGRduIuEenJnXsONg3tzal7JjoaAd29kzIyCeHFpXfi9uLKuqp35vLWvqqaWxY2GfndsY9KOhn93bWDakIiCenJq"
    "zJGJgXlxZNaQioR+dGz8xsfJy8vG/MTGx8XHwAZcUUlDMSA+b2RdVko7QnFnY15RPS9uZWBZSTVOc2diW1A/THFkXVRIOThxZ2JZ"
    "TUBAb2JbU0g4P3FkXVZKOz1uYlpQQTBAcGVcWEk+MW9kXlZGNkdxZF5YSzZHcGNbVUczPXJnYFdMOzNvZWBYTDg5cWZfV0w6RHFm"
    "XVZINztyaGFYSjxIcGNcVEY3UnNnXldJO0ZxZl9XSTlRdWtlXU0/R3JkXVZIPF91Zl9ZTT8DWlVUUkc+CV5XVFFHOwtgW1pVTUUN"
    "YVpXVEtDDGFbV1JKPwZdVVJNRToKYFhTUUo/DGFbVVJIOwhgWldTSkIMYVpWUktIBF1VUkxEQAthWFROQzwLYVpVUEc/DmNYU09I"
    "Pg5iXFdSSUIGXlROSD84CmFXUE1DNg1iWFVPSD4SY1lVT0Q3EmRaVk9GQAlgVVBMQDcQY1hUUEc7FGZbVlBHORNkWVNPQz0YZ1xY"
    "Uko6FmVWUUtBMR1oWVZSSDsnalpWUEY0ImlcV1NMOyxsYFpUTUEhaFhTTkc2KmpcV1JLOztvX1tYTjw2bl5ZVU49Nm5gXFdPPS1u"
    "XVhSTD4wbl9ZU009O3FjXVdSQz9xYl1YUEVbdGRfWVFDP3NiWVRNQ1d0ZF1YUUZrd2RcWFNLWnhmXllTSGR4Zl5bVkl2emtiXFVO"
    "cHttY19XUop+cGVfV1J7fnBoY11Xg39xaGFaVnZ7al9XTD6AfWxkXFBBCF9XUk9JQRBiWVRRSEESZF1YVE1FGmVbVVJLRRtmXllV"
    "TkIKYFdSTkQ3D2VdWFJIQRVmXVhSSj8UZl5bWFFGGGdfWlZMQA9jWFNOQzYbZlxYUEk/EWZbVlFIPx5nXVdSRzwiaF1ZU0pCEGVZ"
    "VE9ENxhmWVZSRjshaFpVUEU4K2lcV1BFNyZrX1tVSTwaZlhTUEg3J2teWVRMOydqXFdTSzohaltXU0o6MGxeWVJMPCtqW1dRSjY3"
    "bVtXU009RW9eWVRLODhvX1tXT0A4cGBbWE5DPG9fWVVOQ0dxX1lYTz5Rc2FbV1BETnVkXVhQSFJ1Y1xZUUZedWJaU0xEXHdmXlpR"
    "S1x3Zl9bVk1peWhfW1VJcXpoYFpUSH18bGJeVVF0fm5lX1pTioByaWJbVYR/cmVeVlWRgG9mYVdWpIRvY1hJPa2DbmJYTj8WZVpU"
    "T0Y+GWZdWFJKPhJnXldSSkAbaV9aVEtDH2hgWlVMQRZkV09JPzQeZ1xXUEU7HWlfWFNLPydrYFtVSkIra2FcV05ED2ZZVExEOy5q"
    "XVdTSkEyaltWUUU4MmxfWVNKOzFsYV1YTEEcalxVUEYxKm1eWFROPDVtXVZSSDc6bV1YVE47N29gWldOPiNrWFFLQjEqbV1YVEw7"
    "O29eV1RQPUhxX1tWTz1AcF5YU0s+NnBeWFJKP0pyX1hSSz9UdGRdWFFIVnViXFhRQm12Y1tXUUZVdWRaVU9FU3ZjWlVMQ3Z5Z19b"
    "VU53empgWlRKentpYl1YTXR9bmFbVFB4fW5kXVVMjoBxZVxVUpuDc2hiWlWNgXJnYVlRxYx2aFtHOMuMdmhcSToXZ1tVTUE3Gmpf"
    "WVJIPyJqXFdPRT0kbGJdV05FJ2thW1VLRR5qXVhSSz8rbWFaVEk+KmxeWFFHOyxuYlxTSj44cGJbVUtAKWxbVExEOC1tX1hRSTc3"
    "bl1WT0Y0QXJiXFZOQThxYlpVTj48blpUTkc3PHFgWVNKPEhyX1hTSzxWdGJbVk88SnNiXFdLPU5zXlZPRDhGcmBaU0tATnVhW1VP"
    "QVN2Y1tVTUNVdmNcV1BCY3djWFJKP3F5ZltVT0Vqe2leWVFJdXxoXVhTRYR9aV9ZUUmVf25jW1RLkoBxZFxSTo6BcmlgWVKTg3No"
    "YFVTloN0aF9XVtuUf3FhRzbelH1wYEc0M21fWlNHOT5wYVtSRjpHcGJbU0k/OnBhWVJHPEBxY15XSj9BblxWT0QzRXFhWlRJOkJy"
    "YlxVTj5QdGJcVkw7VHRkX1hMPTlxX1lQRDVSc2FbVUxBQ3NiWVNJPEx1ZF5ZTkBRdmNdV08/SnNgV1JFPV51YFdQSD1ed2JbVk0/"
    "cnplXllPQ255Zl9YTkJjeWRZUUtBbXpnW1RNRnt8aF5WT0V3fGlgWVRLf3toX1dPR5OAcGRbTkuWgXNpYVhVmYN0aWBVUK2Gd2lg"
    "VlOehHVpX1VT6p2FeWtUM+ydh3pvWTtGc2RdVkk3b3dlXllOOWd3ZV9ZT0FkeGZgV048VndnYVxQO1R1YFpVSjtYdmNcVk09YXhn"
    "YFpQPG96Z2FbVEBeeWdgWUs9YnlkWVFKO2x5ZV5YTUB0e2deWE9Bgn1pYVpRRHl9amJdVUh4fGpeWE4+hn1rYVhPQpCAa19ZUUWZ"
    "gm5jXFJGjoFtYVtVSKCDc2ZeUk2Sg3RpYllRs4d4a2NXUa6He3BmXVath3lsZVpV76eThntmM++lkoiAbThheWhfW1E0fHtoYFxV"
    "OoF+amNdVD2OgG5oZFpBjH9sZF9XQHt8aGBZUDqGf2tkX1hDmIBtYl1VQpiDcGdhWkmKgW9lXVRDkYBuY1xVRZeCcGhhWEimhXRo"
    "YVlNrYd1aGFYSJ+Ec2hjXlGqh3ptYlhLsId5bWZeT7yJfXFoW0zMjH5xZ1xQxot/cmpgWPGunZGIeU7zrp6VjYBOgX9tYVxVPZSA"
    "bWVfWEiMgnBmY1tIloRyaGJdSKeEcmhhW0eWhHRrZF5OuYZ1aGJaSLSGdWpkXE6vh3ZoYltJu4h4bmZhTruJfnNqX1DFi39yaF5P"
    "uIt/dGtgU8iOhHlvYlfCjYF1bmVd9rWqoZyXePa1pp+WjnGZg3NoYllMtIh5bmdeULqJeW9qY1W7iXluZmJZv4h4b2hiUtCMgXds"
    "X1PQjoB4cGVZ0Y+EfHJpXNaSiX92bmPNj4V+dWpb+762sKummPi9ta6qpJLRjYV9dmph0I+Gf3dsYM2QiIN6cWrakoiCe3Jq3JKL"
    "g31ya/zGx8jJxMH8xsbGxcG7FWVUSkIzI2t4aF9aSz5feWpiXE1AYXdnXldMO2x6a2RcTD9peWphWU49bXppX1dEN253ZV1VRzdm"
    "eWhhWk4/Z3hnX1pNO2V6bGVdTTxseWhgWUk3d3trZFtOPmJ5aWFbSjddeWljXU07X3hnXlhIOW97bGVeUUNcd2hgWUs6eXxsZF1N"
    "Qm15aWBYSjuBfWxiWkw8enxqYFhMP4Z+bGNcTEAKYVdTUEhAEWNaVVJLRhllW1dTTEgdZVpVUUtDE2deWVRLQgxjWVNORTwRZVxX"
    "Ukg+I2heWVNKQx5pYFpVTT8faF1YVk5EFWVZVU9GPBhoXVhUSD0baFxXUkY9I2peWFNJPyZrYFpVSkAdZVZRTEE6J2laVVBFPCJq"
    "XFVPRDQtbF9bVEk/LGxgW1VMQiZqWVVRSTUzbV9aVk09NW1dWFJLPD1vX1lUSzkxbmBcWU88Mm5dVlBFN0FxYVlWUT5KcV9aV1A/"
    "VHNiXltSQktzY15aUD9Lc19YVU0/T3NiXltVRmF2Y11ZUURcdmNdWlJCYXdlX1pUS1t3ZFxZVEhzemdgXFdRaHxrY19ZTn97aWFb"
    "VEiEfWpiW1NJfH5vZl9aWI5/bmVhWlmQgHBoY1pWlINyZl9YVp+Cc2hjW1awhXBkW0s6o4RxZVxMPxRlWlRQRkAgaF9bVk5GH2he"
    "VlJKQilqX1lVTEQha2JbVk1GHmdaVVNIPiZpXlhTSkMva19aVUtCLW1iW1ZMQi1rYFtVTUMcaFpTTkQ4KWtfWlNJPDBtYFpWTEAu"
    "bl9ZU0o9Mm5gW1RJPCVrW1dTSzk0bl5YVEs4M29fWVVPQEdxYltXTkBHcWFbV005L2xaVE9HN0pwX1hTTDo+cV9bWFFDV3RhWVRP"
    "PE1zYVtXTz5Ncl5VUUg9T3NgW1dRQFp2Y11YUkNqd2VeWFBBYXhkXFlPRWl4ZFtWUUVceGZfWVdKfXxpYF1WS3t8aF9bVUeGfWhe"
    "WVJJiX9vYlxSTZKAcWVeVk+PhHVpYltVmYN0aWJaVaGCcWVdU1HEjXlrXEw5xox3aVtKNyxqXFRORDwwbF9ZUkY+N21eWFFIQDRv"
    "Yl1WTkQ4b2JdWU1EJWteV1BEOi5tX1hSRDsybV5YVEtARHFiXVdOQUZxY1xWTEBDb11XUkg2OW9gWlJKPkhyYl1XTj5Oc2NcVlA/"
    "VHRkXVlRQ0BxXldRRzhGcV9XUUk4V3NfWVNMQVF2ZV1ZUkJndmJcVVA7THJfWFJKPVd1YVdRST5pdmJaVU9BcHlkXFdOQ2x4Y1tV"
    "T0NueWZaVU5BhnplWlRLQH59aF1aVEZ1f21iWlRLgX9sYVxYS5WAcGVdUVCkg3FmXlNQoYV1a2RdW5mGd2tlW1alhHNnX1pZ4ZR8"
    "b2FKNN2Tf3BhSzY1bl9ZU0c8Q3BiWlNJQUNxYVpURzhPc2NcVEc8Q3JjXFNHN0lyYFlURjlMcl9XUEM3VXNiXVVMPVl2ZmBaTUBV"
    "dWNdVks/WXNeV1NHOFZ1YFhTSThmd2JbVkxAaHlmX1dMPF93ZFxYTUJYd2JaVEpAZnhkW1VMRWp5ZV1YT0VnemVdWVJFentoYFpS"
    "RXV6ZlpRSj99e2ddVk9GeH1oX1tVTJOAbGFaUkuDfmpfWlRFnYNyZV1PTKyFdWtiWFCfhXZpYFZOroh3a2JWUrOHd2tjVlbrnop8"
    "cVM06p2Hem9WOFJ1YVxVSDhad2RcVko3YHlpY15RP255Z2FZUD9feGZgW1FBaHhjXFVJN2R4ZV5ZTz5ieWVdWU0+cX1qZGFWRn98"
    "aGBaUT9leWNZVkw+dnxpYFtQQ4V9aF9bUEKMfmliW1FDf35qY15URG59al9YTj6SgG1hW1RLjoFvZV1VTJ6EcWVdVkiagW1iXFZJ"
    "kIJzZ19QSKqFdmliVE2th3lsZVtRuIh3bGNZVa6Iem5mWlHwppKGe2k176aTh3xoPHN7Zl1ZTzh+fWtkYFc+gH5rY15RPpWAbGZf"
    "Vz+PgG1lX1NAgn9rYVxTO5OAbGNeVT+kgm5jXFVCjINvZWBbSZ6DbmRgV0KWgnBlXlZKnoRyZ19ZRqmFcGVfWUiuh3VpZF1KqoZ0"
    "aGJXRr6JfG5mWk24iXpxamFQyIx9cGhdVMiOgHVuY13JjX5za2FT86+glYx6TfKtnJGNglORgW1jXlVCnIJvZmNdR5yDcWdiW0ij"
    "hnJoY11Jn4RxZ2NbS56EcmdiXEu0h3RqY1tJq4h3a2RdS8CJdmpjX069iXdqZF5QuouAdGtgVMCMgXZsYVDLjoJ4cGdZ0I+EenJp"
    "Y9iPg3hwZlv3tqmknJd99bWooJmTfLSHdWhjWUmsiHdtZmBVw4p6bWdgV86OfXJsY1S9jH5xamFVxI6Ff3ZrYsWNgnlyZlvVkIR6"
    "cWda05GHfnRrYtOPhnxzaFn7v7ewrquj+b21r6ypnM6QiIF7bmbZkYqBem1k25KKgXtwX+KUioJ7cWTdk4qAenBj/cfJysjKxvzG"
    "xsbEwsA8bldLQzEglYBtYlxOPJiCb2VdUEODgW5kXE09koBtY11PP4+Aa2BZTD2bgmthWkw/goFtY1tKOpCCbmNbTTuagWxjW0w5"
    "noRwZV1PP4yAbGJbTDiVg3BkW08/m4FsYFhLPKCDb2RdTj+cgm1iWUs+qYNuY1xOQZ2Eb2ZfT0CthW9kXUxBpIRuYVpPP6WFcWZc"
    "TkATZ1pVUEc/HWpeWVNLQihqXVhUT0gra19aVU5GMGxhW1hSUBpoW1VPRDoua15XUkhCMWxfWlZORjBsX1lUST8qbGBbVk1IKmtc"
    "V1JGOCZsXllTSD09b15YU0Y8OHBgXFdORUJwYl5ZTkQ0bVtWUUc1MG9fWlVPP0RwX1lTSjo/cWFbWE4+TnNiXVpSRkFwXFVRRjY8"
    "c2BZVE9AUnNgWlZOQFt1Yl1aVEVSdmReWk9CXXVgWVRMP1p3Y15bUkh2eWNeWVFAb3pkXltWTHF6Z2FdVEpsemVbV09Ffn1rYlxW"
    "TYh/bGJeWE+Ef2xiXVhOiH5sY11WTYOAb2VcV1ShhHNoYFdRpoV1amRaV6iFdWpjWVedhXRoYVtZu4x4al1LQMiNdmlcTkAsa1xV"
    "TUI7N25gWFNLRDhvYVtWT0U+cGNcVk1DOHBjXVdQRy1tXVhRRj02b2BaVEo7PXJjWlVLPFNzY15YTkdQcWJcVk09Q3FfWFFHOVNz"
    "YFlUSj1JcmFcVk4/U3NiXFdNPkd0ZV5ZTkJNcl1VTkg5XXZiXlhRPVR2YlxXTDtheGRdWVFAXnhmX1lSQVV3YltWTEBjeGNcVUw9"
    "ZXlmX1pSRnN8aF9bVEh6eWNdV01CYHplW1RNRY1+aV5ZUUaHfmlgWlNJjn9rYVpWTJCBbmVeWE2bg3FnX1dTp4RyZ2BWT6OFdmpj"
    "WVO8h3drZV1Ztod2a2NZV+CUf3JlTzvhlX5yZU8+QnBeWU9HPUpyYVtUSD9YdWRfWU9GUXRiW1JIP1B0ZF9ZTURIcl5YUUY2UHVj"
    "XFVKPFx2Y11XSDlhdmReV00/ZHdlXVZMO2Z3YltVSjlreGNcVks8b3lkXVlOQWV6Z2FdU0Z4e2VdWU48Z3ljXVdKO3J6ZF1WTkFw"
    "e2VdV009hX5pXlhUSoN+aF9ZUEJ8fWhcVU5FhH5pYFpTS4aAa19ZUEeCgGxhW1RKjIFuYVtSSqKEc2lfU1KphnZpYFVStol4a2Ra"
    "WbeKe29kWViuiXltZVlS7J+LfnNbOOidhntvWTtbdmNaU0g1Y3llXldMPXF5ZV9ZUDpwemhiXFE/Z3pnYVtRP3h6Y11XSThwemVe"
    "WVA9eHxmYVlOPIB9amReVUF8fWtlY1hBgHxkXVdLPYZ+aF5YTkOPf2deW1FFjYFqYFxTSZuCa2RdUkGDgGxgWlBFioFtYVpSRpeD"
    "b2RcVEurhXJpYVdMooNuYVlORK+GeGtjWFGzh3ZpYVpVwol4a2NVTLmLfXFpXlm9inxwZ15X8KeTh3tnNPCmkol+ajV5fWpiXlY+"
    "iX5pYltSOI9/bWNcUjmQgm5nYFY9loFtZWFXQH6AbGJcVDuJgW5lX1VDmIFsZF5WQp6FcmlkX0ibhHFnYVpFqIRxY1xSQ6KFcWRg"
    "WEeph3ZsZV9Ov4l0ZmBbSreHdmtjWUS/inxvZltSxYt8cWhhVcmNgHNpXEzSj4J1bGFZz46AdW5jV/SwnpWNflDyrZ2SinxSpoRw"
    "Z2JaP6ODb2VfWEalhXFoY1xLp4dzaWdhTayGc2llYEmxhXJnYlhAtYh0aGBbR7qJeWxlX1LBi3luaWJQvop5bWhgUMeMfnJqYFTH"
    "jX90al1Ny4+CdWpeVdyRhHhxaVzOj4R5cGVZ+LeooJeNbPe1qKCXi2y1inpvaF5SsYp6b2lhVbyKem1lXlXNjXxya2JYx419cmxn"
    "W8aOhHtyaGDHj4R6cmhZ3ZKGe3JnW9qSiH12aV/WkoqAeGxh+b63sq2omfm+tbGtrJ/PkYiAeW9h2ZKKgXhrY9+VjIR9c2fhlY6F"
    "f3Np3JSMg3xvX/3IysrKyMb9xsXFw7+8WXhhUkY0IbmIcmRaSzzBiHNmWk0+s4dyZVxLOMKKdWdcTD+3iXRoX1A/yIt2aV9PQLSJ"
    "dGZcTja4iXRmXUw6wIlzZFhINcGKdmhfTz2vh3NlW0o8sYl1Zl5OQLiKdWdcTju6jHhqX1FCtop2aV9LQMOMd2lfT0HIjnlrXk9A"
    "yYx1ZllKPyZrXVVQSD81b2JbVk1ERm9fWVNKREBwY1tUTUQ8cGJcV05FNW5bVU5EO0RyY1tUSUE/cmJcVElBUHRkXllORFZ0ZF5W"
    "ST5CcmBaVEo7S3RjW1ZLOlN1YltVTD5ZeGZfWVFCV3dmX1xTR1R2YVpWSzlldmJbVkw/cHhjW1ZOPm95Z19ZUD5wemdfWVBBZnhi"
    "WVNMQmh5ZFpVS0B8fGVcVU1Fc3xoX1pWRoF7ZVtWTUN9fmleV1JHj4FtYltTSoiBbWJbVk2hhG9kX1dOioJvZF1WTqeDcmdfVVSg"
    "hXVmXVRPqoZ1aGFXU7eId2tiV1S2iHtuZV1V4ZR+b2NMOtyUf3RmUUBPcmFcVUk9SXNjXFZIP0t1ZWBZSz1id2dgW05EZ3dlXlhK"
    "P0l0YlxWSz1XdWVeV0w9anhmYVhNP3t6ZWBZTEBremhgWVA/VndiW1NIPGR6Zl1YTjtpemZgW1I8dHtnX1dMPXp9aWNbUkFye2Rd"
    "VktBiH1nXldQRX99Z15WS0KNgm1lYFpNioFsZFxTQ4d9aVtUTESHf2pfW1JHkIJtY1pRR5+CbmNcU0yggW1iW1JHqIZ1aF5STKiI"
    "eGpfU1C+iXhrYldTuYp4a2JWUreJeWtiVVLrnIh7cVs67Z6JfHFZO2R4Y1tURzZbeWdfWU5AjH1oYVxSP3V8Z2BaTDx2fGpkXVJE"
    "entlXVdNNXV8aGJbTzuEf2piXE88hn5pYVxUQo6AbWVgVUOFfmddVks7jYFrYFlQQHmAamJbUUGfg25lX1RHoIJtZWBWR5SBbF9Y"
    "UEWmg29jXVJHl4VxZV5USq6Hc2liW02ohG9kW1FHsoZ1ZlxSTLaIeGtgV1G9iHprYVZTxIt7b2RYVciMe29mX1jvppOGfWs48KeU"
    "iH9qPYmAaV1YTjyDf2pkXVM+l4FsYlxUPZuEcGdhVz+GgnBmXlU4nYBqYFpRPKyEbmJdVEGrhW5jXVM+p4ZzamRaRJiFcGdgVkSv"
    "hXBkW1JDuYd0aGFaS7aJd2ljW0zLjHhtaGJPv4p3amJYR76MfXBoWk/IjH5wZVtNzI6Ac2pcVNSPgnNpX1XQj4BzamFW866dk4t9"
    "VPKtnJOMfE2dg21jXlhFoYRzZ2FZRaqGcmhkXEqlh3RpY1pJpId0aWNaRbCIdGZeVUjBiXZrY1xKw4t5bWVgS8eNe21nW0vDi3hs"
    "ZF1JyY2BdGleU9KNf3FoV03Lj4R2bGBU05GEeG9jWNqRhnluY1n2t6ukn5iA9raooZuSeL+Kem1lWkzDi3lsZV1Rz418cmpjWceO"
    "fnNrY1jPjX1waGJW2pCEeG9kVtGRg3hwZljYkod7cmVb25KHfHRnXNyUiX5yZ135v7ezramY+761r62nltOSioJ5bGDglI2EfXJo"
    "1ZOLgnlrW+SXj4eAd27jlY6EfXJl/snNzszJxf7GxsjHx8GVg2xcTTYi1JB5alxLQN2SfXFkUEXek35vY01A05F8bWBRQdeSfW1g"
    "TjzbkntuYVJA1JJ9cGBKN9yTf3BfUD7bkXtrXkk135J7bl5PQ9aRfGxfTDjZk39wYlBAy5F9b2FMPt+Tfm5fTUHflH5wYUw54JWB"
    "dGRRPktzYlpSRT1QdmdfVUw+V3ZjWlFHPmJ3Z2BZTkNdeGdgV0xDWXViW1NHOmh3ZV5VSkBkeWdhWU8+dXpoYVhORWx6Z19aUUFt"
    "eWNcVUw/aXtoYVlQQW18aGBbVEOaf2hiWlA/kn5pYVlQRHR8Zl1WTkKLf2heWE4/k4BpYFlMRZGBbGJaUkaJgGtiWlFEnIFsXlZM"
    "QZOCbmNaUU+ihXBjXlVHrYVwZFtUS6GFcmZfWE22iXhrYVRTu4p6bWFXT7yLe21jWFfVjXtuZFpavot8bmdYUuqdh3ltVjnsnYd8"
    "cl4/bnplXVZLPWd6Z2BaTj1xfGliWk9BeHxoXldOPYV9amJbUUKHfWddV04+i39pYVtPP4B+amNeVkmUgWtjXFBCjYFsY15SQYSA"
    "al5YTD2kg2xjXFFCl4NuZWBVSKqDbWFYUD+lhHBoYVRIp4RxY1tRSKqFcmVfV0yrh3RqYVZHuIl2aWBXT7WJdGhhV02yiXlrYFZT"
    "sIl6bWBVSMCLfG1kVlDJjn1wZlpTw4x/cmdaVe+nk4d7azvvpZKFe2o/jYBqYFlQO5iDbmRfVUOYgm5jXlM6poVwZ2BWRKWDb2Zg"
    "Uj6agm1hW1E/qYVwZ2JcS7GIcmhhW0ash3NoYlpIuIdxZmBYRbuIdWlhWUXCinVqYFhGxIp1Z19YSL6Nem1kWkzIjHpsYlpJyo1/"
    "b2RZS9SPgHJqX1DVjoFzaF1S3ZKFdmxgWNeRgnVqYFjyrZ2Si4FT866bjoV6T6KFcWReVT6yhnBnX1hBuYdxZF5XSbGJdWpkXUiq"
    "iHNpYlpIq4l5bGNZS8CLeGtkX0/CjHpqY1tLyo17bWZfUcqNfHBlXE3Nj4N3bF9T05CFdm1hUtaRhHlvYVXglYp+c2hX3JOHe3Bl"
    "U/i5rKGcknP1tKefmZN8xIt6bmVaT8WMe29nXU7Rjn1vZ2BTzI+AdWxlW9SOfnJqYVbSkYd8cmZd3pOIf3RnWd+Ui4F1al/ilYyB"
    "d2lZ3JSKfnVpYfvAt7GtppL6vbWuqqea35SLgnpsWuOUi4N5bmLklYyGfHBo5JiQhn9yZeGXj4Z+cWn/ycvMy8nH/cfJy8zLzMOL"
    "cmFPNCPpmoR5aFE86pmEd2lTQOaZhXdnUTnomYV4aVI955qEdmhRPeiZgnVmUDzmmoV2ZUs77JuFdmdRQOaZg3VlTDfqmoR2aVBB"
    "6JqEdmhNPeydh3loUkDrnoh+cl467Z6JfW9ZRGN6Zl1VSTZ8fGhhV01Bcn1oYlpMPIt+bGVfUUSEfmpjW01Af31oYFlPP4WAbGNc"
    "Tj6Ff2tjXlFAm4JrZFxOPomBa2RcUkOSgGlgWE1An4NuY11RQ5+Db2RfU0S0hnJpYVVKpIVvZ2FVRqOFcWNYUEOyiHRnXlJFt4lz"
    "Zl5USb+KdWpgVkq8inVqY1tPwot8bmFSSsyNfnJpW1fOjn5wZFlU1I+BcmhbVs2Of3NqWlTwppOFe2Y38KaShntnO4eBa2NbUjSl"
    "g25mYFZDpYVuZV9WQaSGcGdhWUOzhXBlYFg9moRvZV5VQKiGcGReVUS/iHJpZFhFvYl2a2RcSMOJdWhiWEaziXZmXVRCwYx4a2Fb"
    "Tc+NeWxkWkrYjntvZV5QzI56a2JaSs6PgXJoW0zckIBzalpN25KEdWtcUtaThnxvY1rYk4Z6cGRY9K+ekoh6UvKunpSMfFKshnFl"
    "W1VCtol1aGFVRLmJdmpjWkfBi3dsZV5Kt4p2bGZhR8qMd2xkW0jOjHprY1lLzY17bmdeUNeQfG9pX03OjnxuZ1xM0ZCEd21gVsqR"
    "h3txZVbYk4d9cmZZ5JWIfXRkVNyUiX10Z1r4t6mgmZF197WooJmRd8aNfG9nXlfUj31yaFtQzY5+cWldUNmRgHFnXk3SkYJ2bWNZ"
    "2pOIfXRnXNiTh351a1zklouCdmVY5peNhHtsYuOWjIF5a2H7v7iyrqia+r+3srCuoOKVjIN6amDglZCFeGld45iRiX9uXuKYk4yD"
    "dmvlmJKLg3Vq/cjLzMvGv/7IycrJx8TdlHxuYEQe7aGNgHVbOe6ijYB2YUTupI+EeWA87qKOgndeQO2hjX5xVzjuoox/cFk57aKO"
    "hHhePu6jj4J3YD7too6AcFc57aSRhHlfQ/Cnk4Z4ZDvuppOHfGpAo4NtZF5SPKGEb2hhVkKphXBoZVlFsIZxamVYQ6GGcWhgVkCy"
    "h3JoYVZDt4l1a2NVR5+IdWtlXUy8iXRpYVdHwot4b2hgUbWLem5lXEvDjHdpYVZE1498bWVdSduQfXBnX0zPj3xxaGFP0JGEdmta"
    "S9SRhXZrXFHck4Z6b19U4JaLfXNhVuOUhnlsXVDzrp2TiHlR8q6gl4+DWrWIdGljVkO3inZrZl1Hxox5bmdeScCMeW5oX0nBi3pv"
    "aF9LzI57bmdZSdaPfXBqYEnVj35xaGBJ3ZF/cmtkUdCPgHNpX07elIl+cF9S3pSIeXBjVtWUin91ZFrkloyCeGpa3paKfnVnVfe3"
    "qaGZkHv1tamhmo96xo1+cmtgUteQf3FpYVXXkIJ2bGFR1ZGDd2xmXNuSgnZvZlznlo2DeWdX45WLgXlpXeKYj4R5bF3nmJCFfHBg"
    "5JiQhXtrWvrAurayrKH6vrWxrqqe5ZePh31wX+KXkYiBcWDnmZSKg3Zm5JqUjYR2ZumYkIuHem7/ycrNzMnG/sfIycfFwO2fi31y"
    "XSHxqpeJfW418amYjINxQvGrmo2Cbzrzq5mNgm8+8qybj4RxPPKrmo6DdELwq5uRhnNA8aubkYV0P/SvnpKKe0vzrp6VjYFSvYh2"
    "aWFZQbOKd2xlXEPLi3dsaF9FwIx6bmdgRdCMeW1nX0HPj31vZ15E15GBdGxkT9mRgXJrY1DZkH9zamBM0pKFeXFsWeOVi391Yk7i"
    "loyAd2tW4JWMgXZmVOeYj4N4aVXml42CeGlW9rapoJmOcfW2qqKZjmzSjoBzamBR2ZGAc2pkVteRgXVqY1XelIV6cmlU3ZKEd29m"
    "VuGWj4N5alzjl42DeG1c5ZiQhnxuWeeakol/cl/nmpKIfm9d+b+5s6+snvq9trGvrJrlmJOLgnRj5pmTioJ1ZeaZlYyCc2TsnJaO"
    "hXVj6JqVj4Z6bv3IzM3MyMT9x8nLy8fH8amWioBwP/SxopmQg1L0r6KYkIRa9LKmm5OEVPWypZqUiV31sqSZk4NZ9bOkmpGFW/e2"
    "qJ2WiWf2tqqjnZV31pGEeG5jTdiSgnZvZ1Ldk4V4bmVQ4JSFeXJmVtmThXpxalfomJOLgHBd5ZmSiX9vYOaZk4qAcmHrmpOJf3Bc"
    "6pqUiH9xWfrAu7Sxrp76vreyrqmZ6ZqUi4FxXeqblo6HfGPpm5iRiX1o652YkIh7a+ucl5GLfWj+yMzMy8rK/8fKysnHw/Sxo5uU"
    "i2r5u7GqpZ6C97etp6Gcg/i8s66poIb4ubGrpJ2F+7+3r6mjkPm9uLOvqpfpnJuXkIR565yYkYl7aOqdm5WOgW/snpyYj4Nv6Z6c"
    "lpCBb/7Hy8zMycv+x8rLysnK+LivqKSjlfvCwL69t6j8wcC9uLWt/8fLzczN0PzGyMnJxsL7w8bHx8jJ"
)
PF = _pf_unpack(_PF_B64)


import gc

gc.collect()
gc.freeze()  # Keep the import-time heap out of later collections: a full collection costs more than the 1 ms budget.
