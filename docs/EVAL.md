# Evaluation + data pipeline (load when testing or analyzing)

## What "run against the sample hands" can and can't mean
- Recorded hands **cannot replay a different strategy**: opponents' later actions depend on ours. Use histories for **diagnostics and modeling**, not as a scoreboard.
- **Scoreboard = local simulated tables** (`poker-agent play`) against a fixed gauntlet, with fixed seeds, over many tables.
- **Diagnostics from histories**: our automatic (failed) decisions, chip and point delta by street/position/stack depth, discard quality (vs the best keep in hindsight
  at revealed showdowns), opponent tendencies by team, showdown-revealed ranges by action line.

## Standard eval run (build box), logged as one line per run in the strategy file
1. `poker-agent check bot/agent.py`: must pass.
2. Latency: time `act` over ≥10k real decisions with `time.perf_counter_ns` (including memory encode/decode). Report p50/p99/max µs. Gate: p99 < 300 µs, max < 800 µs.
3. Gauntlet: `poker-agent play bot <opponents...> --tables N --seed S --no-history`. N ≥ 500 for a decision and 200 for a smoke test. Report avg points, place distribution,
   and **failed decisions (must be 0)**. Use the same seeds when comparing strategies. Points per table are noisy, so report ±1.96·sd/√N.
4. Gauntlet composition: starter examples (`check_or_fold`, `min_raiser`) + our previous best + archetype bots in `tools/opponents/`
   (tight, loose-passive station, maniac, shover). Once real data exists, add population-fit clones.

## Result line format (append to the strategy's Results section)
`YYYY-MM-DD | commit | gauntlet/seed/N | pts avg ±CI | places 1/2/3 % | fails | p50/p99/max µs | WINS: … | SHORTCOMINGS: …`

## Ingesting tournament hand histories
- Downloads arrive per round from the team page. Store them on the build box under `~/work/data/rounds/<round>/` (gitignored). Never commit them.
- Stream with the `starter-kit/hand-history/read.py` pattern (`gzip.open`, header, then public/private pairs). Filter `fillers[seat]`.
- Write analysis scripts in `tools/` that print **compact summaries** (tables ≤ 30 lines), so data never enters agent context raw.
- Rebuild visibility by replaying `events` in order. Never use the end-of-hand `cards` snapshot for earlier decisions (future leak).
