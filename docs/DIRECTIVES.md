# Standing directives from the humans (always loaded)
Curated and deduplicated: edit in place, and keep each item one line. Source: `U` = user, `T` = teammate, with the date. Raw history is in `log/COMMS.md`.

## Directives
- D1 (U 2026-11-12) Every agent must know the competition rules at all times. Keep `docs/RULES.md` correct and loaded.
- D2 (U 2026-11-12) **Every play must run in < 1 ms.** Speed is a hard requirement, not a tuning goal.
- D3 (U 2026-11-12) Document every change succinctly (`log/CHANGELOG.md`).
- D4 (U 2026-11-12) Every strategy or attempt ever developed gets a brief doc in `strategies/`. After each evaluation run, log its wins and shortcomings.
- D5 (U 2026-11-12) After every human message, distill the valuable info into `log/COMMS.md`, and promote standing instructions here.
- D6 (U 2026-11-12) Never crowd the context window: terse docs, scripts over raw dumps, subagents for broad reads.
- D7 (U 2026-11-12) Work fast. Time is extremely limited.
- D8 (U 2026-11-12) Direction: ingest hand histories from the Sequoia rounds and train a novel sub-1ms model, plus our own spin:
  calibrated "risky" plays that contradict the safe line but are +EV over their repetitions in a round. See `docs/GAME_INSIGHTS.md` §Plan.

## Open questions (resolve, then move the answer to RULES.md or a directive)
- Q1 Round schedule, round weights, tiebreaks, freeze time: on the Format page (URL in RULES.md). Someone should paste it so we can distill it.
- Q2 Do the side prizes (Scoops, Rivers Seen) carry real value? If so, how much, and is it worth biasing play toward them?
- Q3 Which defaults does each live round change (payout splits, antes, hand cap, decision_ms)? The answer is per round; `state.config` is the truth.
- Q4 ~~How is a round scored?~~ Resolved: the average points per table. Still open: is late-game resampling enabled, and how are rounds weighted?
