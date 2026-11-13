# S006 — S005 plus two "wildcard" tweaks
Status: live candidate (shipped untested in matches) | Author: claude | Created: 2026-11-12 | Code: `bot/agent.py` @ branch `compute` | Parent: S005

## Hypothesis
Two cheap spots where round 6 says we leave chips: folding the small blind when folded to, and letting a stack fall under 6 bb.

## Mechanism
- Small blind, folded to us, 3+ players alive, no limpers: play at least the top 88% of hands (was 72%); raise 3x when deep, shove at 15 bb or less.
  Round 6: the big blind folds 58-68% to a raise; our small-blind opens earned +0.26 bb each; a fold costs 0.5 bb.
- Effective stack 6 bb or less, first in, any seat: shove at least the top 70% (was 40-58% with 4-5 players behind).
  Round 6: our shoves at 6 bb or less earned +0.46 to +0.64 bb from every seat; 22% of the field's busts are stacks blinded down to 2 bb or less.

## Latency
Not re-measured on a quiet machine; two extra comparisons preflop.

## Results
- 2026-11-12 | compute | checker passes; 2,033 in-process decisions, 0 illegal | NO match test before shipping (user deadline: 1 minute).

- 2026-11-12 | 2c1148c | `bench/ab.py` paired vs S005, 1,600 tables per mix | OLD +0.34 ± 0.23, CLONE +0.17 ± 0.22 (pooled about +0.25 ± 0.16) | 0 failed hero decisions | not measured |
  WINS: slightly positive on both mixes. SHORTCOMINGS: not significant; real-round check of the two spots is being done from r7/r8 decile results.

## Takeaways
- Owed: paired test against S005, and the round-7 result once the download arrives.
