# Strategies: index and protocol
Every strategy, variant, or sweep ever tried gets one file: `S###-short-slug.md` (next free number), copied from `_TEMPLATE.md`.
After each eval run, append a result line to the file and update its row here. Never delete a file: mark it `dead` with the reason.
Status: `idea` → `wip` → `tested` → `live` (currently uploaded) | `dead`.

| ID | Name | Status | Best pts avg (gauntlet, N) | p99 µs | One-line verdict |
|---|---|---|---|---|---|
| S000 | starter check/fold | tested-by-design | n/a | n/a | Placeholder that only plays legally. Baseline floor. |
| S001 | Andrew baseline | tested | not logged | not logged | First real bot (submission 2ebb3aca). Superseded by S002. |
| S002 | Andrew v2 push/fold | tested | not logged | not logged | Table-size ranges, ≤15 bb push/fold, pot-odds defense (submission 753c68d0). Superseded by S003. |
| S003 | Andrew v3b opponent tracking | tested (superseded by S004) | not logged | not logged | Per-seat preflop stats in memory + field priors (round 13b7f112), range-based shove calls (submission 9771cf39). |
| S004 | Data-driven hybrid | tested in round 6: **14.31 pts real field (10,003 tables), rank 35/111** | 14.52 (own-versions mix, 250) | 178 | Tight deep 5+ handed, no cold-calls, capped jam-calls, postflop fold discipline. +5.4 pts over S003 on matched seeds. |
| S005 | S004 tuned on round 6 | tested in rounds 7-8: **15.30 pts real field** | 15.02 vs S004 13.12 (paired, own-versions mix, 1,200) | about 116 (CPU time) | Wider shoves, re-shoves, early opens, short-shove calls, big-blind defence; no deep preflop stack-offs. |
| S006 | S005 + wildcard tweaks | tested locally (+0.25 ± 0.16 vs S005) | 17.19 OLD / 14.41 CLONE (1,600 each) | 116 (CPU time) | Small blind attacks 88% when folded to; shove top 70% at 6 bb or less. Shipped on a 1-minute deadline. |
| S007a | S006 + code-review fixes | tested locally (base of the S007 build) | 17.27 OLD / 14.44 CLONE / 13.34 STRONG (1,200 each); +0.55 ± 0.18 vs S006 | 112 (CPU time) | Calls priced on chips we can put in (short-stack fold leak), memory shape reset, GC freeze. |
| S008 | S007a + more re-raising | tested locally | +0.21 ± 0.27 vs S007a (800 x 3) | not measured | Three constants; neutral. |
| S009 | "berserk" maximum aggression | **dead** | -0.61 ± 0.45 vs S008 (500 x 3) | not measured | Deeper shoves and wider steals lose. |
| S010 | S007a + interim postflop + short-handed | tested locally | +2.00 ± 0.25 vs S007a (1,200 x 4) | 95 (wall) | Two candidates merged mid-run on a one-minute deadline. |
| S011 | S007 build (six upgrades) + verifier fixes | tested locally (superseded by S012) | 20.86 OLD / 18.82 CLONE / 17.73 STRONG / 21.03 FIELD2; +1.90 ± 0.36 vs S010 | 86 (wall) | Push/fold in points, postflop retune, preflop caps, short-handed, exact ICM, per-seat adaptation. |
| S012 | S011 + blinds 3-bet by seat, heads-up solver, one-board bets, limp trap, refreshed priors | **live candidate** | 21.02 OLD / 21.38 CLONE / 20.36 STRONG / 22.02 FIELD2 / 16.84 CLONE2; +1.82 to +2.07 vs S011 (about +1.0 on the round 9-11 clones) | 82 (wall) | Second multi-agent pass; team-archetype lookup and variance gambles tested and rejected. |
