# S009 — "berserk": maximum aggression
Status: **dead** | Author: claude | Created: 2026-11-12 | Code: `bench/dead/s9_berserk/agent.py` | Parent: S008

## Hypothesis
The user asked for the riskiest possible strategy. Shove deeper from the steal seats and as chip leader, steal wider, 3-bet more.

## Mechanism
- Shove zone 15 → 20 bb with 1-2 players behind and heads-up; 25 bb as chip leader with 3-5 alive.
- Button first-in range at least 60%.
- Deep 3-bet range x1.2.

## Latency
Not measured.

## Results
- 2026-11-12 | uncommitted | `bench/ab.py` paired vs S008, 500 tables per mix | OLD -0.38 ± 0.78, CLONE -0.38 ± 0.80, STRONG -1.04 ± 0.76; **pooled -0.61 ± 0.45** | 0 failed hero decisions | SHORTCOMINGS: negative on all three mixes.

## Takeaways
- Dead: more open-shoving loses. We already shoved 2-3 times as often as the top 15, and in points the weaker shoves with 3+ behind lose against a fold (STRATEGY §13.1).
- Variance per table does not move a rank that is an average over 10,000 tables.
