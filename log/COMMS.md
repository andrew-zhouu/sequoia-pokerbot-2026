# Comms log: distilled value from human ↔ agent exchanges (newest first)
Format: `## YYYY-MM-DD · <who> → <agent>` followed by ≤3 bullets of durable value. Standing instructions are also promoted to `docs/DIRECTIVES.md`.

## 2026-11-12 · user → claude (feasibility: sim hands + sub-1ms model)
- Asked how well an agent (Fable 5.2, ultracode) can generate sim hands and train a "SOTA" sub-1ms, near-deterministic classifier from sim + real data.
- 4-agent review (estimates): sub-1ms + deterministic ≈85% feasible with lookup tables or a numpy MLP. A measurable gain from a learned classifier in a few hours is ≈20–30%:
  the target is undefined, real labels exist only at showdown, the sim opponents are trivial, and eval noise is large. Pitfalls → EVAL §Sim harness.
- Recommended MVP: a 3-card two-board preflop equity table (eval7, no engine) + population frequency tables → a field-clone bot → a matched-seed v2-vs-v3 latency/determinism gate.

## 2026-11-12 · user → claude (data volume)
- ~10k+ hands of real Sequoia-server history expected within ~30 min (from ~18:30 local time).
- Agent's assessment (→ EVAL §Data budget): enough to fit opponent and population models and per-team fingerprints. Not enough to train the poker model itself
  or to score our strategies (use simulation for both).

## 2026-11-12 · user → claude (official "Build and submit" page)
- Round score = average points per table over thousands of 8-seat tables. Active bot snapshotted at round start. Folded into RULES §Scoring.
- The upload test match has **no time bank** (>10% failed decisions → rejected). Plus legality gotchas, memory semantics, fork/thread limits, sandbox, upload limits → RULES.
- The Format page (schedule, weights, tiebreaks) still needs reading → Q1. The 3-folder `play` command is 3-handed and unrepresentative: always fill 8 seats.

## 2026-11-12 · user → claude (sync)
- Teammate Andrew pushed a preliminary Pittsburgh bot (f065577, active submission 2ebb3aca) with bench/ latency tools + tools/upload_bot.sh.

## 2026-11-12 · user → claude
- Asked for an agent paradigm: rules always internalized, succinct change logs, a `strategies/` dir with per-run wins and shortcomings, and a comms log. → D1–D7.
- Strategy direction: train a novel sub-1ms model on Sequoia round hand histories, plus "risky" plays designed to be +EV over x repetitions per round. → D8.
- Agent's response (see GAME_INSIGHTS §Plan): EV is linear, so a risky play must be +EV per instance (measured fold equity), except in convex spots (short stack,
  side prizes) or against adaptive opponents. Data is best used for opponent and population modeling. The model should be offline MC distilled to tables or a tiny MLP.
