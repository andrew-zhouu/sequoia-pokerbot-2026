"""Offline reference evaluator for Pittsburgh (double-board, three hole cards, discard after
the turn). Monte Carlo over opponents' hands and the remaining board cards, with full card
removal from one shared deck. Returns the hero's expected pot share (0..1); each board pays
half the pot, ties split that half.

Opponent model: three-card hands from the top `r` fraction of preflop hands (by the bot's own
preflop percentile), each keeping the pair with the best made hands on the two four-card
boards (a cheap, sensible discard). Not for use inside act(): this is slow by design.
"""
import importlib.util, os, random
import eval7

_spec = importlib.util.spec_from_file_location(
    "botmod", os.environ.get("BOT", os.path.expanduser("~/work/bot/agent.py")))
bot = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(bot)

CARD = bot.CARD
ALL = list(bot.ALL)
PAIRS = bot.PAIRS
ev = eval7.evaluate


def share(hero2, opps2, b1, b2):
    """Hero's pot share at showdown: half per board, ties split that half."""
    total = 0.0
    hobj = [CARD[c] for c in hero2]
    oobj = [[CARD[c] for c in o] for o in opps2]
    for b in (b1, b2):
        bo = [CARD[c] for c in b]
        h = ev(hobj + bo)
        others = [ev(o + bo) for o in oobj]
        best = max(others, default=-1)
        if h > best:
            total += 0.5
        elif h == best:
            total += 0.5 / (1 + others.count(h))
    return total


def cheap_keep(three, b1, b2):
    """The pair with the best summed made-hand value on the current boards."""
    best, keep = -1.0, None
    for i, j in PAIRS:
        h = (three[i], three[j])
        v = bot.made_value(h, b1) + bot.made_value(h, b2)
        if v > best: best, keep = v, h
    return keep


def _sample_opp(deck, rng, r):
    for _ in range(200):
        idx = rng.sample(range(len(deck)), 3)
        cards = [deck[i] for i in idx]
        if r >= 1 or bot.percentile(cards) >= 1 - r:
            for i in sorted(idx, reverse=True): deck.pop(i)
            return cards
    cards = [deck.pop() for _ in range(3)]
    return cards


def equity(hero, b1, b2, nopp=1, r=0.4, samples=1000, seed=0, hero_keep=None):
    """Expected pot share. `hero` has 2 or 3 cards; boards have 3, 4 or 5 cards each.
    With 3 hero cards and boards short of 5, the hero discards after the turn using
    `hero_keep(three, b1, b2)` (default: cheap_keep)."""
    rng = random.Random(seed)
    dead = set(hero) | set(b1) | set(b2)
    base = [c for c in ALL if c not in dead]
    keep = hero_keep or cheap_keep
    total = 0.0
    for _ in range(samples):
        deck = base[:]; rng.shuffle(deck)
        opps = [_sample_opp(deck, rng, r) for _ in range(nopp)]
        x1, x2 = list(b1), list(b2)
        while len(x1) < 4: x1.append(deck.pop())
        while len(x2) < 4: x2.append(deck.pop())
        h = tuple(hero) if len(hero) == 2 else (keep(hero, x1, x2) if len(b1) <= 4 else None)
        if h is None:  # river already out with three cards: best pair by showdown (no discard left)
            h = max(((hero[i], hero[j]) for i, j in PAIRS), key=lambda p: bot.made_value(p, x1) + bot.made_value(p, x2))
        os2 = [cheap_keep(o, x1, x2) for o in opps]
        while len(x1) < 5: x1.append(deck.pop())
        while len(x2) < 5: x2.append(deck.pop())
        total += share(h, os2, x1, x2)
    return total / samples


def discard_equities(hero3, b1, b2, nopp=1, r=0.4, samples=600, seed=0):
    """Pot share for each kept pair (in PAIRS order) at the discard, same samples for all."""
    rng = random.Random(seed)
    dead = set(hero3) | set(b1) | set(b2)
    base = [c for c in ALL if c not in dead]
    tot = [0.0, 0.0, 0.0]
    for _ in range(samples):
        deck = base[:]; rng.shuffle(deck)
        opps = [_sample_opp(deck, rng, r) for _ in range(nopp)]
        os2 = [cheap_keep(o, b1, b2) for o in opps]
        x1 = list(b1) + [deck.pop()]; x2 = list(b2) + [deck.pop()]
        for k, (i, j) in enumerate(PAIRS):
            tot[k] += share((hero3[i], hero3[j]), os2, x1, x2)
    return [t / samples for t in tot]
