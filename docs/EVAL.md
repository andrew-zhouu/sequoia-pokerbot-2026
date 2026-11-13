# Evaluation + data pipeline (load when testing or analyzing)

## What "run against the sample hands" can and can't mean
- Recorded hands **cannot replay a different strategy**: opponents' later actions depend on ours. Use histories for **diagnostics and modeling**, not as a scoreboard.
- **Scoreboard = local simulated tables** (`poker-agent play`) against a fixed gauntlet, with fixed seeds, over many tables.
- **Diagnostics from histories**: our automatic (failed) decisions, chip and point delta by street/position/stack depth, discard quality (vs the best keep in hindsight
  at revealed showdowns), opponent tendencies by team, showdown-revealed ranges by action line.

## Standard eval run (build box), logged as one line per run in the strategy file
1. `poker-agent check bot/agent.py`: must pass. Run it in a **clean venv** (kit requirements only), because `check` only catches `poker_engine`/`pokerkit` imports.
2. Latency: `bench/latency.py` (real engine states, in-process). Over ≥10k decisions, with memory encode/decode and thread env vars = 1, report p50/p99/**max** µs.
   Gate: p99 < 300 µs, max < 800 µs. The max matters because the upload test match has no bank. Also time the first call after import (cold start).
3. Gauntlet: **always 8 seats** (repeat folders): `bench/compare.sh SEED N DIR...` (vs the examples) or `bench/h2h.sh SEED N A B` (4v4).
   N ≥ 500 for a decision and 200 for a smoke test. Report avg points, place distribution, and **failed decisions (must be 0)**.
   Use the same seeds when comparing strategies. Points per table are noisy, so report ±1.96·sd/√N.
4. Gauntlet composition: starter examples (`check_or_fold`, `min_raiser`) + our previous best + archetype bots in `tools/opponents/`
   (tight, loose-passive station, maniac, shover). Once real data exists, add population-fit clones. The live field is other teams' bots, not the examples:
   beating `check_or_fold` proves little.

## Result line format (append to the strategy's Results section)
`YYYY-MM-DD | commit | gauntlet/seed/N | pts avg ±CI | places 1/2/3 % | fails | p50/p99/max µs | WINS: … | SHORTCOMINGS: …`

## Data budget (what N real hands supports: rough)
- ~10k hands ≈ 40–70 tables ≈ 60k opponent decisions. **Good for:** population preflop frequencies (±1–2%), coarse postflop fold rates by street × size bucket
  (±5% needs ~100 instances per bucket), and per-team fingerprints (exact sizes, open frequencies) when there are ≤~50 teams.
- **Not good for:** training the poker model (use offline simulation), measuring our own EV (≈50 tables gives a points SE of ≈±2.5), or fine-grained showdown ranges
  (only shown hands, a biased sample). Weight recent rounds most: teams re-upload, so old data goes stale.
- Pipeline: real data → opponent clone bots → 8-seat simulation (millions of hands) → tune our strategy there.

## Sim harness facts and pitfalls (from code review 2026-11-12, not yet measured)
- The engine is the organizers' own rules code. Drive it in-process with `SitAndGo(...)`: `decision()`/`apply()`, as in `bench/latency.py`. Dealing is seeded per hand
  (`Random(f"{seed}:hand:{n}")`). `table.log[i]` has every seat's 3 dealt cards plus `sealed` kept/discard, which makes card labels perfect.
- Estimated throughput is ~250–1,000 hands/s per core with cheap bots (unmeasured), and far lower if the sim bots run their own equity math.
- **Sim hands are only as realistic as the sim opponents.** check_or_fold and min_raiser produce degenerate hands, so fit field clones from real data first.
- Pitfalls: `state.board` is board 1 only, so read `state.variant["boards"]`. Filter rows the table marked `automatic` (fallback actions) out of training targets.
  `bench/latency.py` shares one instance across same-type seats, so stateful clone bots would leak between seats. The in-process sim does **not** enforce 1 ms,
  bank or memory limits. Card-only equity labels are vs **random** hands, not vs the ranges opponents actually continue with.
- Train/serve skew: training features must come from the **same functions** `act()` uses, run on engine `GameState` objects. Never re-implement them.

## Ingesting tournament hand histories
- Downloads arrive per round from the team page or the round page, as the full set (large) or a subset. Start with the subset when time is tight. Store them on the build box under `~/work/data/rounds/<round>/` (gitignored). Never commit them.
- Stream with the `starter-kit/hand-history/read.py` pattern (`gzip.open`, header, then public/private pairs). Filter `fillers[seat]`.
- Write analysis scripts in `tools/` that print **compact summaries** (tables ≤ 30 lines), so data never enters agent context raw.
- Rebuild visibility by replaying `events` in order. Never use the end-of-hand `cards` snapshot for earlier decisions (future leak).
