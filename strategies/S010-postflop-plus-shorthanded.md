# S010 — S007a + interim postflop and short-handed candidates
Status: tested locally (superseded by S011) | Author: claude | Created: 2026-11-12 | Code: not committed as its own commit; rebuilt inside S011 | Parent: S007a

## Hypothesis
Two candidates of the S007 build were already testing clearly positive mid-run; merging them was the fastest real gain when the user needed a file within a minute.

## Mechanism
- Interim "postflop" candidate (thresholds from our own realized decisions).
- Interim "shorthanded" candidate (ranges with 4 or fewer alive).
- Merged with `patch`, no conflicts.

## Latency
2026-11-13, quiet machine, 4,491 decisions: wall p50 24.7 / p99 94.7 / max 140 µs.

## Results
- 2026-11-12 | uncommitted | quick check vs S007a, 160 tables, CLONE | +2.81 ± 1.25 | 0 failed.
- 2026-11-13 | uncommitted | `bench/ab.py` paired vs S007a, 1,200 tables x 4 mixes | **+2.00 ± 0.25** (OLD +1.40, CLONE +2.90, STRONG +1.08, FIELD2 +3.21) | 0 failed hero decisions.

## Takeaways
- Reading the interim test files of running candidates gave a real, tested improvement in one minute.
