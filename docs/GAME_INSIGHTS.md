# Strategic implications of the format (load when designing strategy)
**Superseded where it conflicts by `docs/STRATEGY.md`, which is measured on five practice rounds.** Known corrections: the 250-hand cap is never reached; early
accumulation matters more than survival; flat-calling and bluffing after the flop lose; the discard is already near its ceiling.
These are reasoned claims, not proven results. Verify them in simulation and record the outcome in a strategy file. Edit this file when evidence disagrees.

## The variant
- **Double board halves everything.** The nuts on one board wins half the pot. Real value comes from hands strong on **both** boards (scoop equity).
  One-board hands are worth about half pot, so size bets and calls accordingly.
- **3 hole cards** give 3 two-card subsets: more combos, stronger average hands, more draws. Hold'em starting-hand intuition is miscalibrated.
  Pairs + suitedness + connectedness compound. Value ≈ max over subsets plus flexibility across both boards.
- **The discard is free EV.** It's a pure optimization over 3 keep-options × 2 boards, made with 4 cards known on each board. It is cheap to compute
  (6 `eval7.evaluate` calls for made-hand rank, plus out counts). Never take the fallback (fallback = lowest card, often wrong).
- On flop and turn we play 3 cards against boards where opponents also hold 3. Equity runs closer than in hold'em, and draws are live on 2 boards.

## The tournament
- **Round score = average points over thousands of tables**, so per-table variance washes out and only expected points per table matters.
  A play that is −EV per instance can't be rescued by repetition. Each round snapshots the active bot at its start, so time uploads before rounds.
- **Points, not chips.** 50/30/20 for the top 3 (or a random split). ICM makes chips concave, so avoid high-variance spots when stacks are mid/large, especially near
  the bubble (4 left). Always pull `state.config.payouts`.
- **Blinds escalate fast** (20 hands per level, 250-hand cap). Starting depth is 100 bb, and by roughly hand 100 most stacks are under 15 bb.
  **Late-game push/fold correctness** is likely the largest single edge, and it is precomputable as lookup tables.
- At the hand cap, ICM splits the remaining points. Survival with chips matters, and there's no need to bust everyone.
- Busting early scores 0. Variance is only welcome in **convex** regions: short stacks needing a double-up, or chasing side prizes.

## The opponents (other teams' bots)
- Likely many simple or exploitable bots: tight-passive, min-raisers, shovers, calling stations. Exploitation beats equilibrium against them.
- Seats are anonymized per table, but bots have **behavioral fingerprints** (fixed bet sizes, timing-free deterministic rules).
  Offline, learn per-team signatures from named histories. In-game, classify seats after a few actions using memory, then counter-exploit.
- Per-seat stats (VPIP, PFR, fold-to-raise, aggression, showdown strength) fit easily in memory with `struct`.

## Speed engineering
- Python call overhead dominates: ~0.5–2 µs per eval7 call, ~5–20 µs for a numpy op on tiny arrays, ~50–150 µs for a LightGBM/ONNX single-row predict.
- Prefer precomputed lookup tables (numpy arrays loaded at import, up to ~50 MB zip) and hand-rolled tiny MLPs (numpy dot) over framework inference.
- Monte Carlo equity at decision time is too slow for good accuracy. **Distill** offline MC into tables or tiny models instead.

## Plan (direction from D8; refine as results arrive)
1. Fast, legal baseline: 3-card preflop table, two-board made-hand + draw scoring, discard optimizer, ICM push/fold under ~15 bb. 0 failures, p99 < 300 µs.
2. In-memory opponent stats → threshold adjustments (exploit over-folders and over-callers).
3. Hand-history pipeline → population and per-team tendencies → tune thresholds, bluff frequencies, fingerprint classifier.
4. Distilled equity model (offline MC labels → table or tiny MLP) replaces heuristics where it measurably helps.
5. Calibrated aggression ("risky plays"): only where measured fold equity makes it +EV **per instance**. A −EV play repeated x times is still −EV.
   Justified exceptions: convex spots (short stack, side prizes) and anti-adaptation against bots that track us.
