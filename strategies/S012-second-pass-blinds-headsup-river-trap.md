# S012 — second deep pass on S011: blinds, heads-up solver, one-board bets, limp trap, refreshed priors
Status: **live candidate** | Author: claude | Created: 2026-11-13 | Code: `bot/agent.py` @ branch `compute` | Parent: S011

## Hypothesis
S011's remaining gap to the best teams sits in four places the first pass did not rebuild: blinds facing a late open above 25 bb, heads-up play,
hands that are strong on one board only, and field constants that had drifted by rounds 9-11. Six candidates in parallel, merged one at a time behind a paired gate.

## Mechanism (module → real-round evidence → step when merged; every number is in STRATEGY §14)
- **headsup**: solved heads-up shove/fold game for this variant (819M deals), best responses by stack and by the seat's own call / shove record (7 new counters),
  re-shove over a small raise at 22 bb or less, shove-or-fold below the top 22% at 15-21 bb. Step +0.18 ± 0.07.
- **river**: heads-up, bet hands that are strong on one board and empty on the other (0.75 / 0.66 / 0.5 pot by class and line), a few river calls by class and line,
  fold "a pair on both boards, top pair on neither" on flop and turn. Step +0.25 ± 0.21.
- **trap** (the one wildcard that pays): first in from a non-blind seat with 3-6 alive, limp the top 7% at 6-15 bb (top 5%, half of them, at 15-25 bb), then go all-in when raised. Step +0.31 ± 0.16.
- **bigblind**: above 25 bb, one open and no callers, 3-bet by the opener's seat: big blind 85 / 80 / 80% against small blind / button / cutoff (60 / 60 / 50% with 3-4 alive),
  small blind 50 / 32% against button / cutoff; scaled down against tight openers and to zero against an opener seen not folding. Step +0.12 ± 0.31 (600 tables), +0.72 ± 0.18 (2,000).
- **priors**: `P_ALLFOLD`, `JAM_WIDTH`, caller split, `PRIOR_*`, `P_BBF`, `P_3B` from rounds 9-11; 5 `SHOVE_PTS` cells, 2 `CALL_PTS` cells and `RE_40` re-derived in points;
  open caps at 15-40 bb tightened. Step +0.32 ± 0.33 (600), -0.08 ± 0.19 (2,000): neutral locally, kept on real-round points.
- **Rejected**: team-archetype lookup (worth +0.03 points per table on held-out rounds, -0.10 ± 0.05 locally); the river "lock bet" (already covered by the river module);
  variance-only gambles (exact ICM shows none gains); the bubble "bully" shove.
- **Verifier fix + guard**: heads-up with small blind == big blind returned an unoffered fold (rescued by `act()`, now `fold_or_check`); `update_stats` is skipped when one call carries more than 1,200 events.

## Latency
2026-11-13, quiet machine, 40 tables, 4,964 decisions, 0 illegal: wall p50 25.2 / p99 81.8 / max 152 µs; CPU p50 25.1 / p99 81.1 / max 156 µs (S011 in the same run: wall 22.9 / 78.7 / 98).
Import 0.07 s. 125,059 bytes. Memory at most about 500 bytes at 8 seats. `poker-agent play` with the real 1 ms limit: 0 failed decisions in 190 eight-seat tables and in 60 upload-format matches
(heads-up, 20 hands, against `check_or_fold`).

## Results
- 2026-11-13 | compute | integrator, `bench/ab.py` paired vs S011, 2,000 tables x 5 mixes | **+1.90 ± 0.23** (OLD +1.08, CLONE +1.84, STRONG +3.87, FIELD2 +1.48, CLONE2 +1.22); vs S005 +6.61 ± 0.26 | 0 failed |
- 2026-11-13 | compute | independent verifier, 2,400 tables x 6 mixes | **+2.07 ± 0.19** (OLD +2.39, CLONE +2.33, STRONG +2.83, FIELD2 +1.80, CLONE2 +0.72 ± 0.43, MIRROR +2.58); top-heavy STRESS mix +0.90 ± 0.44;
  heads-up 1,200 each: tag +1.28, s5b +1.52, s10 -0.13 ± 0.23 | 0 failed | S012 points 22.77 / 20.59 / 20.35 / 21.64 / 17.15 / 17.69 |
- 2026-11-13 | compute | logic verifier, 800 tables x 4 mixes | +2.51 ± 0.40; safety fuzz 187,451 decisions in 53 table setups: 0 illegal, 0 escaped exceptions |
- 2026-11-13 | compute | final bytes (fix + guard), 1,000 tables x 6 mixes, seed ship12 | **+1.82 ± 0.29** (OLD +0.73, CLONE +2.67, STRONG +2.39, FIELD2 +2.19, CLONE2 +1.32, MIRROR +1.42); STRESS +0.96 ± 0.68;
  heads-up top5 +0.52, s10 +0.50, tag2 +1.10 | 0 failed | S012 points 21.02 / 21.38 / 20.36 / 22.02 / 16.84 / 16.28 |
  CLONE2 over all three runs (5,400 tables) +1.01 ± 0.29; STRESS (4,400 tables) +0.86 ± 0.33 |
  WINS: every eight-seat mix positive in every run. SHORTCOMINGS: no real round yet; against the clones refitted to rounds 9-11 the gain is about a third of the pooled figure
  (+0.7 to +1.3 on CLONE2, +0.6 to +1.0 on STRESS); heads-up gain against S010 unclear (-0.13 ± 0.23, +0.50 ± 0.26, +0.67 ± 0.17); priors and bigblind have unstable local signs; betting frequency roughly doubles heads-up.

## Takeaways
- Expect about +0.7 to +1.0 points per table over S011 against the current field, not the pooled +2.
- Kill switches for the first real round: `TRAP_RANK = TRAP_RANK_25 = 2.0` if our limp is raised under half the time; drop the two `hi >= 0.55` one-pair bets if they get called more than 60%;
  `blind_3bet_wide` returning 0 if late openers stop folding about 79%.
- Heads-up in `data/hh.duckdb`, `blind = 1` is the **big blind** (the engine posts it first): older heads-up splits by `blind` have the seats swapped.
