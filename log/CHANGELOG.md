# Changelog (newest first; one line per change; mandatory, see AGENTS.md P1)
Format: `YYYY-MM-DD | agent/human | area | what changed (≤15 words) | why/result`

2026-11-13 | claude | bot | S012: S011 + blind 3-bets by seat, heads-up solver, one-board bets, limp trap, refreshed priors, one verifier fix | +1.82 to +2.07 vs S011 locally (about +1.0 on round 9-11 clones); 0 failed; p99 82 us
2026-11-13 | claude | bench | Clones top5/tag2/med2 (round 9-11 tiers) + generator in bench/clones/gen2; S010 archived; setup_bots.sh knows s7a, s10, s11 | CLONE2 mix is the closest to the current field
2026-11-13 | claude | docs | STRATEGY §14 (S012 build: blinds, heads-up equilibrium, river, trap, archetypes, drift); EVAL mixes; S012 strategy file | Heads-up `blind=1` is the big blind in hh.duckdb
2026-11-13 | claude | bot | S011: six-upgrade S007 build + five verifier fixes (push/fold in points, postflop, preflop caps, short-handed, ICM, adaptation) | +1.90 ± 0.36 vs S010, +4.5 vs S007a locally; 0 failed; p99 86 us
2026-11-13 | claude | docs | STRATEGY §13 (S007 build, S011, rounds 9-11, field drift); strategies S008-S011; S009 berserk marked dead | Rounds 9-11 loaded: 14.68 / 13.39 / 14.08; field keeps getting stronger
2026-11-12 | claude | bot | S008 (more re-raising), S009 berserk (dead, -0.61 ± 0.45), S010 (interim postflop + short-handed, +2.00 ± 0.25) | User deadlines of 20 seconds to 4 minutes
2026-11-12 | claude | bot | S007a: call odds capped at our stack + small-call price floors, memory shape reset, GC freeze, opener fix | Review found short stacks folding at 5:1+; paired +0.55 ± 0.18 vs S006 over 3,600 tables
2026-11-12 | claude | bench | ab.py (fast in-process paired A/B), latency_cpu.py, setup_bots.sh, field clones in bench/clones | 5-10x faster than play, immune to load; 1,600 tables give SE 0.25
2026-11-12 | claude | docs | STRATEGY: fact-check corrections, §12.4-12.7 (rounds 7-8: S005 15.30 pts; drift; S006/S007a; testing) | Rounds 7-8 loaded (20,003 tables)
2026-11-12 | claude | bot | S006 wildcard: small blind attacks 88% when folded to; shove top 70% at 6 bb or less from any seat | User needed a new file in 1 minute; checker + 2,033 legal decisions only, no match test yet
2026-11-12 | claude | bot | S005: S004 tuned on its round-6 results (re-shoves, re-shove calls, big blind, short-shove calls, deep stack-off guard, thin value) | Paired +1.90 ± 0.59 pts vs S004 over 1,200 tables
2026-11-12 | claude | docs | STRATEGY §12: rounds 5-6 (S004 real field 14.31 pts, rank 35/111), top-15 comparison; round 6 loaded | User sent round 6 and asked for a stronger version
2026-11-12 | claude | docs | STRATEGY.md: data-backed ideal strategy + field model; AGENTS/EVAL/DIRECTIVES/COMMS updated | User asked for an extensive strategy document for the teammate
2026-11-12 | claude | tools | hh_load.sh append mode; upload_local.sh (upload without the build box); round 5 loaded | r5 was played by S001: 12.75 pts (field tougher)
2026-11-12 | claude | bot | S004 hybrid: tight deep 5+ handed, no cold-calls, capped jam-calls, jam<=15bb, fold to turn/river pressure | 250 tables matched seed: S004 14.52 vs v3b 9.08 vs v1 13.96 pts, 0 fails
2026-11-12 | claude | tools | hh_etl.py + hh_load.sh (rounds -> DuckDB), build_preflop.py (3-card equity table) | 4 rounds, 4.33M hands analysed in data/hh.duckdb (gitignored)
2026-11-12 | claude | strategies | S003 entry for Andrew's v3b (live); S002 → superseded; RULES lists new bench tools | Keep strategy index current
2026-11-12 | andrew | bot | v3b: per-opponent tracking, field priors, range-based shove calls (e16e08b, active 9771cf39) | Logged retroactively by claude
2026-11-12 | claude | docs | EVAL sim-harness pitfalls; S002 latency estimates (discard ~328 eval7 calls) | Feasibility review (4-agent workflow)
2026-11-12 | claude | docs | EVAL: data-budget section (what 10k real hands can and can't support) | User: 10k+ hands incoming
2026-11-12 | claude | docs | RULES/AGENTS/EVAL updated from official page; S001/S002 strategy stubs added | Scoring, no-bank upload test, legality, runtime facts
2026-11-12 | claude | repo | Resolved .gitignore merge conflict: kept data/jsonl and bench/ ignores | Merge f065577
2026-11-12 | claude | repo | Merged Andrew's baseline bot (f065577) with agent-paradigm docs | Sync before push
2026-11-12 | claude | process | Agent paradigm: AGENTS/CLAUDE.md, docs/, strategies/, log/, changelog pre-commit hook | User request: agents always know rules, log everything
2026-11-12 | human | repo | Added organizers starter kit + bot/ copy of starter agent (commit 0704b6b) | Project start
