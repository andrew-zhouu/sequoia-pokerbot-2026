# S008 — S007a with more re-raising
Status: tested locally (superseded by S011) | Author: claude | Created: 2026-11-12 | Code: `bench/setup_bots.sh` does not rebuild it; diff is three constants on S007a (`362979f`) | Parent: S007a

## Hypothesis
Round 6: re-shoves earned +1.6 to +2.3 bb each and the top 15 re-raise more than we do. The user needed an aggressive file within 20 seconds.

## Mechanism
- Re-shove multiplier over one open at 25 bb or less 1.4 → 1.6.
- Big-blind 3-bet floor 20% → 25% (26% → 30% at 4 or fewer alive).
- Heads-up 3-bet floor 30% → 37%.

## Latency
Not measured separately (three constants).

## Results
- 2026-11-12 | uncommitted | `bench/ab.py` paired vs S007a, 800 tables per mix | OLD +0.06 ± 0.47, CLONE -0.12 ± 0.44, STRONG +0.75 ± 0.47; pooled +0.21 ± 0.27 | 0 failed hero decisions | WINS: none significant. SHORTCOMINGS: neutral.

## Takeaways
- The direction was right (rounds 7-8 later said: widen blind re-raises much further), the size was too small to measure.
