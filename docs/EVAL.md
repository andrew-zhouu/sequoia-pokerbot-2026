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

## Local venv (any machine with `uv`; no build box needed)
`uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python eval7==0.1.11 numpy duckdb ./starter-kit/sdk/agent-protocol ./starter-kit/sdk/agent-sdk ./starter-kit/sdk/engine`
gives `.venv/bin/poker-agent` (`check`, `play`, `pack`) and lets `bench/latency.py` run from `starter-kit/`. Old versions for sparring: `git show <commit>:bot/agent.py > bench/v1/agent.py`.

## Fast paired A/B (preferred since S006): `bench/ab.py`
- `python bench/ab.py --arms base=PATH cand=PATH --opps <7 names> --root <bots dir> --tables 1600 --seed X --procs 8` plays every arm on the same tables in-process
  and prints the paired difference per table. 5-10x faster than `play`, no timeouts under load, SE about 0.25 pts at 1,600 tables. It does not enforce the 1 ms limit:
  measure latency separately (`bench/latency_cpu.py` gives per-decision CPU time and is robust to load; `bench/latency.py` is wall clock on a quiet machine).
- `bench/setup_bots.sh [DIR]` builds the sparring bots (old versions from git + field clones). Standard mixes: OLD `v1 v1 v3 v3 s4 s4 s4`, CLONE `tag tag tag med med station maniac`,
  STRONG `s5b s5b tag tag tag med med`, FIELD2 `tag med med station station maniac v1`, **CLONE2** `tag2 tag2 med2 med2 med2 station maniac` (clones of the round 9-11 tiers,
  field-proportional: the mix to trust most), STRESS `top5 top5 tag2 tag2 med2 med2 station`, MIRROR `s11 s11 s10 s10 tag med station`. Report each mix and the inverse-variance pooled difference.
  `ab.py` prints paired differences against the **first** arm only: list the base first.
- Heads-up check: pass a single opponent (`--opps tag2`). A win is 50 points and a loss 30 under 50/30/20.
- Calibration against real rounds: S005 over S004 was +2.8 (OLD) and +1.4 (CLONE) locally and +1.0 in the field. Local gains overstate; the sign has been right every time so far.
  Levels do not carry over either (S005 scores 12.4 on CLONE2, 15.30 real). The newer the clones, the smaller the gain: S012 over S011 is +2.3 on the old mixes and +1.0 on CLONE2.
- Clone generators: `bench/clones/gen.py` (rounds 1-4) and `bench/clones/gen2/c2.py gen` (tiers of rounds 9-11 from `target.csv`; `measure.py real OUT.csv` rebuilds the targets from `data/hh.duckdb`).

## Judge all-in decisions in tournament points
The hand histories carry `equity_before` / `equity_after` per seat (ICM points). For push/fold, calls of shoves and re-shoves, compare the action's points with a fold's points in the same
cell (stack, players behind, hand-rank band). Chips mislead: shoves with 3+ behind won chips and lost points in rounds 7-8 (STRATEGY §13.1).

## Paired A/B protocol (used for S004/S005)
- Same 7 opponents and the same seeds for both arms, hero in seat 0: `poker-agent play HERO v1 v1 v3 v3 s4 s4 s4 --tables 150 --seed K --no-history`, K = 101..108.
- Dealing is seeded per hand, so the per-seed difference is a paired sample. Report the mean difference and its standard error over seeds. 250 tables gives ±1.3 pts; decisions need 1,200+.
- Each `play` uses about one core. More than ~15 at once on an 18-core machine makes decisions time out (failed decisions in every seat): cap the
  process count or pass `--decision-ms 50`, and always check that failed decisions are near zero and evenly spread before trusting a result.
- Local opponents are our own versions or fitted clones, not the field: a local gain is evidence, not proof. Check the next round download.

## Round analysis pipeline (2 minutes for a new round)
`python3 -I tools/hh_etl.py OUT rN=data/rounds/<id>/hands.jsonl.gz && tools/hh_load.sh OUT data/hh.duckdb append`, then SQL on `data/hh.duckdb`
(tables `actions`, `seathands`, `hands`, `seats`, `teams`; columns in `docs/STRATEGY.md` §1.2). Always check which bot version played from its fingerprints first.
Heads-up (`n_alive = 2`) the engine posts the big blind first: `blind = 1` is the **big blind** and `blind = 2` the button. Do not load into the DB while agents hold it open (use a side file and merge).

## Ingesting tournament hand histories
- Downloads arrive per round from the team page or the round page, as the full set (large) or a subset. Start with the subset when time is tight. Store them on the build box under `~/work/data/rounds/<round>/` (gitignored). Never commit them.
- Stream with the `starter-kit/hand-history/read.py` pattern (`gzip.open`, header, then public/private pairs). Filter `fillers[seat]`.
- Write analysis scripts in `tools/` that print **compact summaries** (tables ≤ 30 lines), so data never enters agent context raw.
- Rebuild visibility by replaying `events` in order. Never use the end-of-hand `cards` snapshot for earlier decisions (future leak).
