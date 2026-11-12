# Competition rules, distilled
Sources: `starter-kit/RULES.md`, `starter-kit/AGENTS.md`, `starter-kit/README.md`, `starter-kit/hand-history/README.md`. Kit downloaded 2026-11-12.
Unknowns go in `docs/DIRECTIVES.md` → Open questions.

## Game: "Pittsburgh" (double-board, 3-card, turn-discard NLHE)
- NLHE betting (blinds, 4 streets, 1 betting round per street), but each player gets **3 hole cards**.
- **Two boards** are dealt side by side: flop ×2, turn ×2, river ×2. Bets are shared and there is a single pot.
- After the **turn betting**, every live player (all-ins included) **discards 1 hole card face down**. The river is played with 2 hole cards.
- At showdown, on each board you play the best 5 of 2 hole + 5 board, using any number of hole cards.
- **Each pot splits 50/50**: half to the best hand on board 1, half to board 2. A tie splits that half. The odd chip goes to board 1.
- Showdown: everyone still in auto-shows the 2 retained cards. Folds, discards, and uncontested winners stay hidden.

## Bot interface
- `act(state, memory) -> (Action, bytes)`. `state.phase` is `"betting"` or `"discard"`.
- Discard: `Action("discard", cards=(i,))`, where `i` indexes into `state.cards`. On failure, timeout, or `cards=()`, the **lowest card** is discarded.
- `state.variant["boards"]` = both boards (lists). `state.board` = board 1 only. `state.variant["discarded"]` = our own discarded card.
- Events: `board` events carry `amount` 1 or 2 (which board). A `discard` event names the seat, never the card. `show` events arrive next turn.
- Key `GameState` fields: `cards, board, pot, to_call, legal_actions, can(kind), history (this hand), events (since our last turn),
  seats[].{stack,bet,status,shown_cards}, button, blinds, blind_level, hands_until_next_level, players_remaining, bust_order, config, time_bank_ms`.
- `Action.fold() / check() / call() / raise_to(total_for_round)`. Ranges are in `state.can("raise").min_amount/max_amount`.
- Failure (timeout >1 ms past the bank, exception, illegal action) means **check if possible, else fold**. A timeout or exception keeps the old memory.
- eval7: `evaluate()` ranks the best 5 of any card list (fine for both boards). `HandRange`/`py_hand_vs_range_*` assume 2 cards: **don't use them for 3-card ranges**.

## Timing and resources
- **1 ms per decision** (platform-measured). Bank: 100 ms per table, reset every table. Memory: cut at 64 KB, travels inside the 1 ms, keep it < 16 KB.
- Python 3.12, CPU only. Libraries: numpy, scipy, pandas, sklearn, torch-cpu, lightgbm, xgboost, onnxruntime, numba, eval7, stdlib.
- Upload `agent.py`, or a zip of up to 50 MB with `agent.py` at its root (`poker-agent pack`). Each upload plays a test match, then shows **Ready** and becomes active.

## Table / tournament format (defaults: always read `state.config`)
- 8-handed sit-and-go, 2,000 chips each. Blinds rise every 20 hands: 10/20, 20/40, 30/60, 50/100, 80/160, 125/250, 200/400, 300/600,
  500/1000, 800/1600, 1200/2400, 2000/4000 (repeats). Antes may exist (`BlindLevel.ante`).
- A table ends when one bot holds every chip, or at the **250-hand cap**. Places pay **50/30/20** points by default, but a round may use
  a **random split of 100 per table**: read `state.config.payouts`. At the cap, the survivors split the remaining points by ICM (`poker_agent_sdk.icm`).
- Two busts on the same hand: the one that started the hand with more chips places higher. Seats are anonymized per table (no cross-table tracking).
- Optional late-game resampling: official points average several continuations, and our download shows only the first.
- Fillers fill short tables. They play, but their points and prize stats don't count.

## Side prizes (raw counts summed across scored rounds)
- **Scoops**: showdowns where one player wins outright on **both** boards of every contested pot. Fold wins don't count.
- **Rivers Seen**: hands where we are still in when both rivers are dealt (all-ins count, folding on the river still counts). Once per hand.

## Hand-history downloads (after each round)
- gzip JSONL (concatenated members, so use `gzip.open`): a header `{tournament_id, you, entries}`, then for each table a public record
  (`iteration, table, seats, fillers, payouts, hands[]`) followed by a private record `{"you": {iteration, table, seat, cards, automatic, private_events}}`.
- Hand: `button, blinds[sb,bb,ante], stacks_before/after, equity_before/after (ICM points), cards (public snapshot), events[]`.
- `raise` amount = total bet for the round. `board` = newly dealt cards. Use stack diffs for exact chip changes (refunds have no event).
- Opponents are **named by team**. Their cards are visible only on show. Discards are never public. Our discards are in `private_events` (`kept`/`discarded`).
- Reader: `starter-kit/hand-history/read.py`. Mechanics and edge cases by location: `starter-kit/hand-history/CASES.md`.
  The sample data is gitignored and lives on the build box.

## Local tools (build box)
`poker-agent check bot/agent.py` · `poker-agent play bot starter-kit/examples/check_or_fold starter-kit/examples/min_raiser --tables 200 [--seed S] [--no-history]`
· `poker-agent pack <dir> out.zip` · `replay <file>` (viewer). `play` prints average points, places, and failed decisions.
