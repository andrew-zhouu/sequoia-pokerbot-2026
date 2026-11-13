# Comms log: distilled value from human ↔ agent exchanges (newest first)
Format: `## YYYY-MM-DD · <who> → <agent>` followed by ≤3 bullets of durable value. Standing instructions are also promoted to `docs/DIRECTIVES.md`.

## 2026-11-12/13 · user → claude (consolidated brief from the other session; "riskiest strategy"; rounds 9-11)
- User merged the other session's brief into this one: no model training now; deeper qualitative analysis; a lookup of how to play by who is in the pot; wildcard high-risk plays; research on optimal play; many parallel agents; a new file every ~10 minutes.
- He asked for the riskiest possible file: S009 "berserk" tested -0.61 ± 0.45 and is dead. Told him risk per table does not move a 10,000-table average. Aggression that pays is blind and heads-up re-raising.
- Rounds: r9 S006 14.68 (rank 26), r10 13.39 (rank 54, not this line of bots), r11 S006/S007a 14.08 (rank 36). Field median rose 12.8 → 13.3. S011 (the verified six-upgrade build) is the current file.

## 2026-11-12 · user → claude (rounds 7-8 data, "new new file in 1 minute", "use fast max ultracode")
- Rounds 7 and 8 were both S005: **15.30 pts/table** each (S004 14.31 in r6). Real-field sequence S003 11.31 → S004 14.31 → S005 15.30.
- User deployed S005, then asked for another file within a minute: shipped S006 (two "wildcard" tweaks, untested at the time; later +0.25 ± 0.16 vs S005 locally).
- User wants multi-agent workflows at maximum effort and short status lines. S007a (review fixes) is +0.55 ± 0.18 over S006; a six-candidate S007 build is running.

## 2026-11-12 · user → claude (round 6 data, "keep strengthening, I expect a new version")
- Round 6 (first 10,000 tables) was S004's first real round: **14.31 pts/table, rank 35/111**, vs S001 12.75 in r5. Real-field confirmation of the hybrid.
- Per-line results and a top-15 comparison drove S005 (STRATEGY §12). Local paired test: +1.90 ± 0.59 pts over S004.
- Lesson: more than ~15 local matches at once overloads this Mac and decisions time out; run tests with `--decision-ms 50` or fewer processes.

## 2026-11-12 · user → claude (practice round 5 + "strengthen our plays")
- Round 5 download added (5,000 tables). It was played by S001 again (VPIP 10.8%, 3.5 bb opens), not S004, and scored 12.75 pts vs 14.4 in r1/r2: the field got tougher.
- User deploys bots himself by uploading `bot/agent.py`; this Mac has no API key and no build-box SSH. Keep the bot a single file and say clearly when it is ready.
- Asked for continued extensive evaluation and stronger plays: S005 workflow (three A/B-tested upgrades, field clones, code review, doc fact-check).

## 2026-11-12 · user → claude (rounds 1-4 analysis, branch `compute`, ideal strategy)
- Gave four practice-round downloads; asked for a fast pipeline, general truths, a long ideal-strategy document, and a coded strategy on branch `compute`. → `tools/hh_etl.py`, `data/hh.duckdb`, `docs/STRATEGY.md`, S004.
- **No high-frequency model yet**: hand-coded rules from the data first, the trained model later (updates D8). Keep all round data in the repo folder (→ D9).
- Result: S001 (tight) scored 14.4, S002/S003 (loose) 10.3/11.3 in the field; the leaks were cold-calls, wide jam-calls and calling down. S004 hybrid: 14.52 vs 9.08 (S003) on matched local seeds.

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
