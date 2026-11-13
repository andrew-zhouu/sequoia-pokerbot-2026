# Competition rules, distilled
Sources: `starter-kit/{RULES,AGENTS,README}.md`, `starter-kit/hand-history/README.md`, official "Build and submit" page (pasted 2026-11-12).
Round schedule, weights and tiebreaks are on the Format page: https://pokerbot.sequoiacap.com/tournament/competitions/2a001a79-3ac7-45eb-b662-e5fa3039a95a/format
Unknowns go in `docs/DIRECTIVES.md` → Open questions.

## Scoring (what we optimize)
- Each round **snapshots every team's active bot at round start**. Changes apply from the next round. No active bot = forfeit, 0 points.
- Scored rounds play the bot at **thousands of 8-player sit-and-go tables**. **Round score = average points per table.**
- Places pay **50/30/20** by default, but a round may draw payouts per table: read `state.config.payouts`. At the hand cap, survivors split the remaining points by ICM.
- Two busts on the same hand: the one that started the hand with more chips places higher. Fillers play, but their points and prize stats don't count.
- Optional late-game resampling: official points average several continuations, and our download shows only the first.

## Game: "Pittsburgh" (double-board, 3-card, turn-discard NLHE)
- NLHE betting (blinds, 4 streets, 1 betting round per street), but each player gets **3 hole cards**.
- **Two boards** are dealt side by side: flop ×2, turn ×2, river ×2. Bets are shared and there is a single pot.
- After the **turn betting**, every live player (all-ins included) **discards 1 hole card face down**. The river is played with 2 hole cards.
- At showdown, on each board you play the best 5 of 2 hole + 5 board, using any number of hole cards.
- **Each pot splits 50/50**: half to the best hand on board 1, half to board 2. A tie splits that half. The odd chip goes to board 1.
- Showdown: everyone still in auto-shows the 2 retained cards. Folds, discards and uncontested winners stay hidden.

## Table defaults (a round can change them: always read `state.config`)
- 8 seats, 2,000 chips each. Blinds rise every 20 hands: 10/20, 20/40, 30/60, 50/100, 80/160, 125/250, 200/400, 300/600, 500/1000,
  800/1600, 1200/2400, 2000/4000 (repeats). Antes are possible (`BlindLevel.ante`).
- A table ends when one bot holds every chip, or at the **250-hand cap**. Seats are anonymized per table.

## Side prizes (raw counts summed across scored rounds)
- **Scoops**: showdowns where one player wins outright on **both** boards of every contested pot. Fold wins don't count.
- **Rivers Seen**: hands where we are still in when both rivers are dealt (all-ins count, folding on the river still counts). Once per hand.

## Bot interface
- `act(state, memory) -> (Action, bytes)`. `state.phase` is `"betting"` or `"discard"`. **Choose from `state.legal_actions`.**
- Discard: `Action("discard", cards=(i,))`, where `i` indexes into `state.cards`. On failure, timeout or `cards=()`, the **lowest card** is discarded.
- `state.variant["boards"]` = both boards. `state.board` = board 1 only. `state.variant["discarded"]` = our own discarded card.
- Events: `hand` (amount = hand number), `ante`, `blind`, `fold`, `check`, `call` (chips added), `raise` (total for the round), `board` (new cards only,
  `amount` = board 1 or 2), `discard` (seat only), `show`, `win`, `stack`. `seat` is None for `hand` and `board`. **Ignore unknown kinds.**
  The first turn at a table receives everything since the table started.
- Key `GameState` fields: `cards, board, pot, to_call, legal_actions, can(kind), history, events, seats[].{stack,bet,status,shown_cards}, button,
  blinds, blind_level, hands_until_next_level, hand_number, players_remaining, bust_order, config, time_bank_ms, variant, phase`.
- eval7: `evaluate()` ranks the best 5 of any card list (fine for both boards). `HandRange`/`py_hand_vs_range_*` assume 2 cards: **don't use them for 3-card ranges**.

## Legality gotchas (each one is a failed decision)
- Only offered kinds are legal. Check and call are never both offered, and there's no fold when checking is free.
- `raise_to` outside `[min_amount, max_amount]` is **not clamped**: it fails, and facing a bet an undersized raise **folds**.
- Floats (numpy's too) are **rounded down**, so a computed size can land 1 chip under the minimum. Always `int()` and then clamp.
- Returning an unoffered kind fails even when the fallback would do the same thing.
- Fallback = check if free, else fold. In the discard phase, the automatic choice (lowest card).

## Timing, memory, runtime
- A decision must return within `decision_ms` (1 ms) plus a small delivery allowance. Overruns drain `time_bank_ms` (100 ms per table, refilled each table).
  A timeout empties the bank.
- **The upload test match has NO bank**: heads-up, up to 20 hands, against a check/fold bot. It rejects the upload if the bot can't start in time, crashes, or **fails >10%** of decisions.
  Local `play` always gives a 100 ms bank, so a slow bot can pass locally and still be rejected.
- Memory: starts `b""` per table, truncated at 64 KB, and travels inside the decision time (≤16 KB costs nothing measurable).
  After a timeout, exception or crash, the **previous memory is kept and that turn's events are re-delivered**. After an illegal action, the returned memory is stored.
  **Memory that makes `act` raise comes back unchanged on every later turn**, so wrap parsing in try/except and reset on error.
- Production: a microVM imports `agent.py` once, then **forks** copies, and each copy constructs `Agent()`. Threads started at import do not survive the fork.
  Load models at import and run one throwaway prediction there (import has its own startup allowance).
- Thread limits: put `OMP_NUM_THREADS=MKL_NUM_THREADS=OPENBLAS_NUM_THREADS=NUMBA_NUM_THREADS=1` (macOS also `VECLIB_MAXIMUM_THREADS`) in `os.environ` at the top
  of `agent.py`, **before** importing numpy/torch/numba. Create ONNX sessions with `intra_op_num_threads=1`.
- Crashes restart a copy, but starts per round are limited. Once every copy is given up, all remaining decisions play the fallback. An exception in `act` fails only that decision.
- The team page shows decisions, missed decisions, restarts, tracebacks and memory-cut notes. **It never shows prints.**

## Sandbox and packaging
- Python 3.12, CPU only, no network/GPU. Imports: stdlib, `poker_agent_sdk`, `poker_agent_protocol`, and exactly numpy, scipy, pandas, sklearn, torch-cpu, lightgbm,
  xgboost, onnxruntime, numba, eval7. `poker_engine`/`pokerkit` exist only locally. `check` catches only those two, so **test in a clean venv**.
- The bot dir is **read-only and non-executable**: compiled extensions or binaries in the upload can't load. `/tmp` is the only writable path (64 MB, no-exec, shared by our copies).
  No files kept between tables and no compute between decisions.
- Upload `agent.py` or a zip with `agent.py` at its root. Limits: **50 MB zipped, 200 MB unpacked, 1,000 entries, 1 MB of code in `agent.py`**, paths ≤512 chars/16 levels.
  One upload per 30 s. `poker-agent pack DIR OUT.zip` skips hidden files and `__pycache__`, refuses symlinked files, and runs `check` on every `.py`.
- Each upload that passes its test match becomes active automatically (unless the competition is frozen). Earlier uploads can be re-selected on the team page.

## Hand-history downloads (after each round: full set or smaller subset)
- gzip JSONL (concatenated members, so use `gzip.open`): a header `{tournament_id, you, entries}`, then for each table a public record
  (`iteration, table, seats, fillers, payouts, hands`) followed by a private record `{"you": {iteration, table, seat, cards, automatic, private_events}}`.
- Hand: `button, blinds[sb,bb,ante], stacks_before/after, equity_before/after (ICM points), cards (public snapshot), events[]`. Use stack diffs for chip changes.
- Opponents are **named by team**. Their cards are visible only on show. Discards are never public. Ours are in `private_events` (`kept`/`discarded`).
- Reader: `starter-kit/hand-history/read.py`. Edge cases: `starter-kit/hand-history/CASES.md`. The sample data lives on the build box (gitignored).

## Local tools (build box: Ubuntu, `ssh ubuntu@<address>`, work in `~/work`)
- `poker-agent check bot/agent.py` · `poker-agent pack <dir> out.zip` · `replay <file>`.
- `poker-agent play A B C ...` seats **one bot per folder (2–10)**. Three folders = 3-handed, where every place pays: **not representative**.
  **Repeat folders to fill 8 seats.** Prints JSON on stdout (avg points, places, failed decisions per seat). `--seed` replays the randomness.
- Ours: `bench/latency.py`, `bench/compare.sh` (matched-seed 8-seat), `bench/h2h.sh` (4v4), `bench/mix.sh` (vs realistic mix), `bench/analyze.py` + `bench/field.py`
  (round-download summaries), `tools/upload_bot.sh`. Real data so far: practice round 13b7f112 (2,500 tables) on the build box.
