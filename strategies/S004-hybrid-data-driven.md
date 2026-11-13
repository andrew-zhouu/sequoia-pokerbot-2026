# S004 — data-driven hybrid (tight deep, aggressive short-handed, disciplined postflop)
Status: live candidate | Author: claude | Created: 2026-11-12 | Code: `bot/agent.py` @ branch `compute` | Parent: S003

## Hypothesis
Four practice rounds (4.33M hands): the tight S001 scored 14.4 pts/table, the loose S002/S003 10.3/11.3. S001 earns early (+2.1 pts at 7-8 handed)
but cannot close (5% wins); S002/S003 close (15% wins) but bust early (40% in 7th-8th). Combine the two and plug the measured leaks.

## Mechanism (all changes relative to S003)
- Deep (>=25bb) and 5+ handed: open ranges x0.6 (7-8 alive) / x0.75 (5-6 alive) from non-steal seats; opens 2.2bb, SB-vs-BB 3bb; never limp.
- No cold-calling raises (lost 1.6-2.3 bb/hand everywhere at 5+ handed): 3-bet/jam or fold. Flat only vs shoves, heads-up, or BB at 3-4 handed.
- Jam-call caps by price: <8bb 40%, 8-25bb 16%, 25bb+ 7% of hands (HU 50/26/10%). Field jams are strong; we called 32-43%.
- Shove-or-fold up to 15bb (S003's 10-15bb min-open-then-fold lost 1.5 pts/table). HU: 3-bet >= 30%, continue >= 55% vs opens.
- Postflop: per-board values (hi/lo). Value bets sized 0.6-0.9 pot, HU flop stab 0.7 pot as aggressor or when checked to, no turn/river bluffs.
  Facing bets: +0.10 equity margin on the turn; river calls by size (>= 2/3 pot needs straight+ or trips with a pair on the other board);
  facing a raise or an early stack-off needs a two-board hand.
- Discard enumerates every other river card (hot path halved).

## Latency
2026-11-12, this Mac under load, 2,608 decisions (bench/latency.py, before the discard halving): p50 39 / p99 284 / max 465 us; discard was the max.

## Results
- 2026-11-12 | compute (uncommitted) | 8-seat vs v1 x3, v2 x2, v3b x2, seed 21, N=250 | S004 14.52 pts | 1st 22.8% 2nd 7.2% 3rd 4.8% | 0 fails | see Latency |
  WINS: +5.4 pts over v3b (9.08) and +0.6 over v1 (13.96) on the same seeds. SHORTCOMINGS: still 23% 7th-8th; opponents are our own old bots, not the field.

- 2026-11-12 | ead73e8 | REAL ROUND 6, 10,003 tables | 14.31 ± 0.20 pts | 1st 17.9% 2nd 11.0% 3rd 10.4% | 0 fails | — | WINS: +1.56 over S001 (r5), +3.0 over S003 (r4); opens, shoves and re-shoves all profit. SHORTCOMINGS: open-then-fold -2.24 pts/table, deep preflop stack-offs, 7th-8th 24.8%, rank 35/111.

## Takeaways
- Field truths behind every number: `docs/STRATEGY.md`. Next: ICM push/fold from `bot/preflop_eq.bin`, percentile-based postflop strength.
