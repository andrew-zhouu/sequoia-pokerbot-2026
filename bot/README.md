# bot/

`agent.py` is the submission: a single file, uploaded by hand. Current version: **S011** (see `strategies/S011-s007-build-verified.md` and `docs/STRATEGY.md` §13).
It needs no other file; the all-in equity table is embedded as base64 at the end (generated from `preflop_eq.bin` by `tools/build_preflop.py`).

Layout of `agent.py`: hand values and discard → preflop rankings (Chen-style percentile, deep-stack ranking, embedded all-in table) → `SHOVE_PTS` / `CALL_PTS` / ICM →
per-seat memory (20 counters per seat, byte layout) → `decide_preflop` → `decide_postflop` → `Agent.act` (every decision is checked for legality and falls back to check/fold).

`agent_experimental.py` and the top-level `experimental/` folder belong to a separate session and are not part of the submission.
