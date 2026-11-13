"""Offline Monte Carlo: all-in pot share of every 3-card Pittsburgh hand -> bot/preflop_eq.bin.

For each of the 22,100 three-card hands (computed once per suit-isomorphism class):
  col 0 pct   percentile rank of the hand by col 1 (0 = worst, 255 = best)
  col 1 eq100 pot share vs one random hand
  col 2..6    pot share vs an opponent holding a top 50 / 30 / 20 / 12 / 6 % hand
All values are bytes (x/255). File = 7 columns x 22,100 bytes, column-major.
Index of a hand = C(c2,3) + C(c1,2) + c0 for sorted card ids c0<c1<c2, id = rank*4 + suit (2c=0 ... As=51).

Showdown model: both players see both turns (4 cards per board), keep the two cards whose made hands
score best across the two boards, then both rivers fall; each board pays half the pot.

Usage: python tools/build_preflop.py [samples_pass1] [samples_pass2]   (needs eval7; ~2 min on 16 cores)
"""
import itertools, multiprocessing as mp, os, random, sys
from math import comb

import eval7

RANKS, SUITS = "23456789TJQKA", "cdhs"
CARDS = [eval7.Card(r + s) for r in RANKS for s in SUITS]
PAIRS = ((0, 1), (0, 2), (1, 2))
TOPS = (1.0, 0.50, 0.30, 0.20, 0.12, 0.06)
ev = eval7.evaluate


def idx3(a, b, c):
    a, b, c = sorted((a, b, c))
    return comb(c, 3) + comb(b, 2) + a


def keep(h, t1, t2):
    best, bv = None, -1
    for i, j in PAIRS:
        v = ev([h[i], h[j]] + t1) + ev([h[i], h[j]] + t2)
        if v > bv:
            best, bv = [h[i], h[j]], v
    return best


def run(task):
    hand, n, seed, pct = task
    rng = random.Random(seed)
    deck = [i for i in range(52) if i not in hand]
    hc = [CARDS[i] for i in hand]
    tot = [0.0] * len(TOPS)
    cnt = [0] * len(TOPS)
    for _ in range(n):
        s = rng.sample(deck, 13)
        oc = [CARDS[i] for i in s[:3]]
        b1 = [CARDS[i] for i in s[3:8]]
        b2 = [CARDS[i] for i in s[8:13]]
        hk, ok = keep(hc, b1[:4], b2[:4]), keep(oc, b1[:4], b2[:4])
        h1, o1, h2, o2 = ev(hk + b1), ev(ok + b1), ev(hk + b2), ev(ok + b2)
        share = ((h1 > o1) + 0.5 * (h1 == o1) + (h2 > o2) + 0.5 * (h2 == o2)) / 2
        if pct is None:
            tot[0] += share
            cnt[0] += 1
        else:
            p = pct[idx3(*s[:3])] / 255
            for k, top in enumerate(TOPS):
                if p >= 1 - top:
                    tot[k] += share
                    cnt[k] += 1
    return hand, tot, cnt


def main():
    n1 = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
    n2 = int(sys.argv[2]) if len(sys.argv) > 2 else 14000
    perms = list(itertools.permutations(range(4)))
    classes = {}
    for h in itertools.combinations(range(52), 3):
        canon = min(tuple(sorted((c // 4) * 4 + p[c % 4] for c in h)) for p in perms)
        classes.setdefault(canon, []).append(idx3(*h))
    reps = sorted(classes)
    print(f"classes={len(reps)}", flush=True)
    pool = mp.Pool(max(2, (os.cpu_count() or 4) - 2))
    eq = {}
    for hand, tot, cnt in pool.imap_unordered(run, [(h, n1, 1000 + i, None) for i, h in enumerate(reps)], chunksize=8):
        eq[hand] = tot[0] / cnt[0]
    N = comb(52, 3)
    order = sorted(reps, key=eq.get)
    pct = bytearray(N)
    seen = 0
    for h in order:  # Percentile weighted by class size.
        m = classes[h]
        p = (seen + len(m) / 2) / N
        seen += len(m)
        for i in m:
            pct[i] = min(255, int(p * 255 + 0.5))
    pct = bytes(pct)
    print("pass1 done", flush=True)
    cols = [bytearray(N) for _ in range(1 + len(TOPS))]
    cols[0][:] = pct
    for hand, tot, cnt in pool.imap_unordered(run, [(h, n2, 9000 + i, pct) for i, h in enumerate(reps)], chunksize=8):
        for k in range(len(TOPS)):
            v = tot[k] / cnt[k] if cnt[k] else eq[hand]
            if k == 0:  # Pool both passes for the vs-random column.
                v = (v * n2 + eq[hand] * n1) / (n1 + n2)
            b = min(255, int(v * 255 + 0.5))
            for i in classes[hand]:
                cols[1 + k][i] = b
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bot", "preflop_eq.bin")
    with open(out, "wb") as f:
        for c in cols:
            f.write(bytes(c))
    print("wrote", out, sum(len(c) for c in cols), flush=True)
    show = lambda s: [CARDS.index(eval7.Card(x)) for x in s.split()]
    for s in ("As Ah Ad", "As Ah Ks", "As Ks Qs", "Ah Kd Qc", "9s 9d 2c", "7h 6h 5h", "Kh 6c Jc", "7c 4d 2h", "Ac 5d 9h"):
        i = idx3(*show(s))
        print(s, [round(c[i] / 255, 3) for c in cols])


if __name__ == "__main__":
    main()
