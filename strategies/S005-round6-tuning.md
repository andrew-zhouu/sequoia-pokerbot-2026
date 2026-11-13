# S005 — S004 tuned on its own round-6 results
Status: live candidate | Author: claude | Created: 2026-11-12 | Code: `bot/agent.py` @ branch `compute` | Parent: S004

## Hypothesis
S004 scored 14.31 pts/table in round 6 (10,003 tables). Its per-line results show which frequencies are too tight (shoves, re-shoves, early opens,
calls of short shoves, big-blind defence, calling re-shoves after opening) and which are too loose (preflop stack-offs at 40 bb+).

## Mechanism (changes from S004; every number is in `docs/STRATEGY.md` §12)
- Re-shove over one open at <= 25 bb: range x1.4. Deep opens with 3+ behind: multipliers 0.6/0.75 → 0.66/0.82. First-in shoves unchanged.
- Call-a-shove: at least the top 38% under 6 bb; caps 20% at 8-12 bb, 18% at 12-15 bb, 16% at 15-25 bb, 5% at 25-40 bb, 2.5% at 40 bb+ (heads-up 4% at 40 bb+).
- Our open gets re-shoved (< 25 bb at risk): call the top 35/24/16/10% of hands by price (under 34/38/42% / above).
- 40 bb+ facing a re-raise: continue aggressively with the top 2.5% only.
- Big blind vs one open: 3-bet >= 20% (26% at <= 4 alive); may call an open of <= 2.7x at any table size when nobody else called.
- Postflop: heads-up thin value bet (0.5 pot) on turn/river after a check; river call margin vs 0.33-0.66 pot +0.08 → +0.05.

## Latency
2026-11-12, measured while the machine was saturated by other matches (load average 54), so absolute numbers are inflated about 2x; same seed, same load:
S005 p50 79.8 us (preflop 72, flop 127, turn 108, river 55, discard 207) against S004 p50 71.1 us (67 / 123 / 113 / 59 / 212). 4,194 decisions, 0 illegal.
S004's quiet-machine reading was p50 34 / p99 178 us; S005 adds about 5 us preflop. A quiet-machine re-measure is still owed.

## Results
- 2026-11-12 | compute | paired vs S004, hero seat 0 vs v1 x2, v3 x2, S004 x3, seeds 101-108, N=1,200 (decision limit relaxed to 50 ms because the machine was loaded) |
  S005 15.02 vs S004 13.12 pts, paired difference **+1.90 ± 0.59 (SE)** | 1st 20.0% 2nd 9.5% 3rd 10.8%, 7th-8th 20.0% | 0 illegal actions in 4,194 in-process decisions;
  about 0.2 load-induced timeouts per table spread evenly over all 8 seats | latency above | WINS: positive on all 8 seeds. SHORTCOMINGS: opponents are our own versions;
  an earlier run of a first draft (wider shoves and opens, since narrowed) was invalid because about 1% of decisions timed out under load.

- 2026-11-12 | 8854958 | REAL ROUNDS 7 and 8, 10,003 + 10,000 tables | **15.30 ± 0.20 and 15.30 ± 0.20 pts** | 1st 18.8 / 19.1%, 2nd 12.6 / 12.2%, 3rd 10.6 / 10.4%, 7th-8th 19.9 / 19.5% | 0 fails | — |
  WINS: +1.0 over S004 (r6 14.31). `bench/ab.py` vs S004, 1,600 tables per mix: +2.81 ± 0.62 (OLD), +1.44 ± 0.54 (CLONE). SHORTCOMINGS: top teams score 19-20.

## Takeaways
- Tune from the bot's own per-line results in the latest round (`tools/hh_etl.py` → `data/hh.duckdb`, queries in the session scratch `r6*.sql`, tables in STRATEGY §12).
