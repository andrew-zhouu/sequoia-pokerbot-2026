# S007a — S006 plus the code-review fixes
Status: live candidate | Author: claude | Created: 2026-11-12 | Code: `bot/agent.py` @ branch `compute` | Parent: S006

## Hypothesis
The code review of S004 (real engine, 300 tables across 10 table configurations, plus corrupt-memory fuzzing) found no illegal action or crash but one real leak and three hardening items.

## Mechanism
- **Calls priced on the chips we can actually put in.** The engine reports `to_call` even when it exceeds our stack; pot odds used the uncapped value, so short stacks
  folded their last chips at 5:1 and better (124 folds in 211 such spots in a 400-table test, 27 of them at 5.7:1 or better). Preflop and postflop odds now use
  `min(to_call, stack)` and the pot we can win. Small calls (< 8 bb at risk) get price floors: any hand at 18% or better, top 85% at 24%, top 55% at 30%.
- Memory that is valid JSON of the wrong shape resets instead of raising on every later turn; `seat_stat` is defensive.
- `gc.collect(); gc.freeze()` at the end of import (a full collection of the import-time heap takes 2.4 ms, more than the decision budget).
- The opener's statistics are never read from our own seat when we opened and face a 3-bet.

## Latency
2026-11-12, per-decision CPU time (`bench/latency_cpu.py`, 30 tables, 3,514 decisions, 0 illegal): p50 32.5 / p99 111.7 / max 199.7 us
(preflop p99 69, flop 94, turn 106, river 56, discard 185). S006 on the same seed: p50 28.0 / p99 116.4 / max 195.2 us.

## Results
- 2026-11-12 | compute | `bench/ab.py` paired vs S006, 1,200 tables per mix | OLD +0.59 ± 0.36, CLONE +0.72 ± 0.29, STRONG +0.36 ± 0.29; **pooled +0.55 ± 0.18** |
  S007a 17.27 / 14.44 / 13.34 pts on the three mixes | 0 failed hero decisions in 3,600 tables | latency above | WINS: positive on all three mixes.
  SHORTCOMINGS: local opponents only; no real round yet.

## Takeaways
- Review the bot in the real engine with odd table configurations (short stacks, antes, 2-10 players): the leak was invisible in round statistics.
