# Comms log: distilled value from human ↔ agent exchanges (newest first)
Format: `## YYYY-MM-DD · <who> → <agent>` followed by ≤3 bullets of durable value. Standing instructions are also promoted to `docs/DIRECTIVES.md`.

## 2026-11-12 · user → claude (sync)
- Teammate Andrew pushed a preliminary Pittsburgh bot (f065577, active submission 2ebb3aca) with bench/ latency tools + tools/upload_bot.sh.

## 2026-11-12 · user → claude
- Asked for an agent paradigm: rules always internalized, succinct change logs, a `strategies/` dir with per-run wins and shortcomings, and a comms log. → D1–D7.
- Strategy direction: train a novel sub-1ms model on Sequoia round hand histories, plus "risky" plays designed to be +EV over x repetitions per round. → D8.
- Agent's response (see GAME_INSIGHTS §Plan): EV is linear, so a risky play must be +EV per instance (measured fold equity), except in convex spots (short stack,
  side prizes) or against adaptive opponents. Data is best used for opponent and population modeling. The model should be offline MC distilled to tables or a tiny MLP.
