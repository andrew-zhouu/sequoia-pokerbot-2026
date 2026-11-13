# Experiments on S004 (one hypothesis each)

- bot/agent.py: S004 unchanged (control, = origin/compute 29660e8)
- S005: re-shove over single opens at 8-30bb (preflop only)
- S006A: river calls with two-board strength; above pot only with straight+ and two pair+ (postflop river only)
- S006B: heads-up river value bets with two pair+/straight+ on one board (observational evidence)
- S006C: 0.5-pot heads-up flop stabs, skipped vs opponents who rarely fold to flop bets (observational evidence)
- S006: A+B+C combined. Built by bench/build_s006.py from bot/agent.py (S004).

Active since 2026-11-13 ~01:20 UTC: S006 (submission a21780d1). Fallback: S004 (667be1ef).
