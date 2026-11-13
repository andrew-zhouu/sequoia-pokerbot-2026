# Experiments on S004 (one hypothesis each)

- bot/agent.py: S004 unchanged (control, = origin/compute 29660e8)
- S005: re-shove over single opens at 8-30bb (preflop only)
- S006: targeted postflop from decision-level evidence: river calls with two-board strength, HU river value bets with one-board two pair+/straight+, 0.5-pot flop stabs only vs opponents who fold to flop bets (postflop only). Replaces a withdrawn blanket bet-or-fold draft.
