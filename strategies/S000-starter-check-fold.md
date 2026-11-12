# S000 — starter check/fold
Status: tested-by-design | Author: organizers (copied) | Created: 2026-11-12 | Code: `bot/agent.py` @ 0704b6b | Parent: none

## Hypothesis
None. This only plays legally. It is the floor every real strategy must beat.

## Mechanism
- Betting: check if legal, else fold. Non-betting phases (discard): takes the first legal action's defaults (likely `cards=()`, so the fallback discards the lowest card).
- Memory: JSON dict of raise counts per seat (example only, unused).

## Latency
Not measured. Trivial; expected to be well under 100 µs.

## Results
- (none yet)

## Takeaways
- The discard path relies on the fallback. Any real strategy must implement the discard explicitly.
