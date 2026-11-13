# S011 — the S007 build (six upgrades) plus verifier fixes
Status: **live candidate** | Author: claude | Created: 2026-11-12 | Code: `bot/agent.py` @ branch `compute` | Parent: S007a (frozen base of the build); supersedes S008-S010

## Hypothesis
Tune every part of the bot on real-round results in tournament points, in parallel, then integrate only what has evidence and attack the result.

## Mechanism
- Push/fold in points with the embedded all-in table (`SHOVE_PTS`, `CALL_PTS`, re-shove floors 45 / 30 / 60%).
- Postflop retune from 367,747 of our own decisions.
- Preflop caps at 15-40 bb, deep-stack ranking, small blind 72% at 15-25 bb.
- Short-handed caps and floors with 4 or fewer alive.
- Exact ICM for all-ins with 3-6 alive.
- 20 per-seat counters in a byte layout, with steal, call and postflop rules scaled by them.
- Five verifier fixes (STRATEGY §13.4). Details and every number: STRATEGY §13.

## Latency
2026-11-13, quiet machine, 30 tables, 3,982 decisions, 0 illegal: wall p50 24.9 / p99 86.2 / max 147 µs; CPU p50 24.8 / p99 83.7 / max 93.5 µs. Import 0.07 s. 88,988 bytes.

## Results
- 2026-11-13 | compute | `bench/ab.py` paired vs S010, 1,200 tables x 4 mixes | **+1.90 ± 0.36** (OLD +1.94, CLONE +1.36, STRONG +3.12, FIELD2 +1.13); S011 20.86 / 18.82 / 17.73 / 21.03 pts | 0 failed hero decisions |
  integrated S007 (before the fixes) vs S007a: +4.50 ± 0.33 (integrator) and +4.48 ± 0.26 (independent verifier, 2,400 x 4) | safety fuzz about 1.5M decisions: 0 illegal, 0 over 1 ms |
  WINS: every mix, every comparison. SHORTCOMINGS: no real round yet; clone opponents were fitted on rounds 1-4; local gains overstate (S005: +1.4 to +2.8 local, +1.0 real).

## Takeaways
- Points, not chips, for all-in decisions. Parallel candidates + integrator + adversarial verifiers found five real defects that tests alone did not.
- Owed: the first real-round result; clones refitted to rounds 9-11.
