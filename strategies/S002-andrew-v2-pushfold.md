# S002 — Andrew v2: table-size-aware ranges + push/fold
Status: tested (superseded by S003) | Author: Andrew | Created: 2026-11-12 | Code: `bot/agent.py` @ ce793cb (submission 753c68d0) | Parent: S001

## Hypothesis
Preflop ranges that tighten or widen with players left, ≤15 bb push/fold, and pot-odds defense beat S001. (Doc stub written from the commit message: Andrew to fill in the details.)

## Mechanism
- Preflop ranges scale with table size. Opens are sized by bb × (size + limpers), and 3-bets go to 3× the high bet.
- ≤15 bb: push/fold (jam or fold).
- Postflop: bets sized as a fraction of the pot. Calls are defended by pot odds. Raises go through a clamped `raise_to` helper (int + clamp, legal).
- Pure eval7 + stdlib (no numpy), so the thread env vars aren't needed yet.

## Latency
TODO: `bench/latency.py` p50/p99/max. Code-review estimate (unmeasured): preflop 10–30 µs (0 eval7 calls), postflop 30–80 µs (12 calls with 3 cards, 4 on the river),
**turn discard 150–400 µs (~328 eval7 calls, `bot/agent.py:110-130`)**. The discard is the hot path, so don't stack a model on it. Deterministic: the only RNG is `Random(7)` at import.

## Results
- 2026-11-12 | ce793cb | — | uploaded, active | numbers not logged

## Takeaways
- TODO after the first eval run.
