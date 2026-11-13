# S003 — Andrew v3b: per-opponent tracking + field priors
Status: live | Author: Andrew | Created: 2026-11-12 | Code: `bot/agent.py` @ e16e08b (submission 9771cf39) | Parent: S002

## Hypothesis
Exploiting each seat's measured preflop tendencies, with priors from the real field, beats the fixed ranges of S002.
(Written from the commit and a code skim: Andrew to correct or extend.)

## Mechanism
- Per-seat preflop stats in `memory` (JSON): unopened chances, opens, faced/folded-to 3-bet, first actions, shoves, faced/called shove. Updated from `state.events`.
- Stats are blended with **field priors from practice round 13b7f112 (2,500 tables)**, bucketed by players left (5+, 3-4, HU), with prior weight 8.
  Open rates are 0.25/0.40/0.58 and shove rates 0.03/0.12/0.24 by bucket. Field call-vs-jam rate is 0.27.
- Range-based calls against shoves, selective 3-bets, small raises at 10–18 bb, and shove-or-fold below 10 bb.
- Memory parsing is defensive (try/except, resets on corrupt or cut memory, `bot/agent.py:225-237`).
- Tooling added with it: `bench/analyze.py` (round summary), `bench/field.py` (field tendencies, per-team fold-to-3bet), `bench/mix.sh` (vs a realistic mix: v1, v2, field ×3, maniac ×2).

## Latency
TODO: `bench/latency.py` p50/p99/max. The memory JSON now grows with seats, so check its encode/decode cost and size (< 16 KB).
The turn discard path is unchanged from S002 (~328 eval7 calls, est. 150–400 µs).

## Results
- 2026-11-12 | e16e08b | — | uploaded, active | numbers not logged (Andrew: add the `mix.sh` result line)

## Takeaways
- First strategy to use real field data (priors). The follow-up is to extend tracking past preflop (fold-to-cbet, river aggression).
