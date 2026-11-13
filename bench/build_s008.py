"""S008 = Aaryaman's latest bot (origin/compute 362979f, bench/a7/agent.py) + ONE change:
river call/fold facing a bet in an unraised pot is decided by exact per-board win probability
against the bettor's range (sampled from the real unseen deck), instead of hand categories."""
import os
b = os.path.expanduser("~/work/bench/")
s = open(b + "a7/agent.py").read()
eng = open(b + "s007_engine.py").read()
eng = eng[:eng.index("def s007_postflop(state):")].replace("S007_K_RIVER = 60", "S007_K_RIVER = 48")
eng += '''def s008_river(state, boards, opponents, bet_frac):
    """Expected pot share on the river vs the range that bets this size: half the pot per board, so a hand
    that wins both boards (scoop) counts double a hand that wins one. None = use the category rule."""
    try:
        if len(boards) != 2 or len(boards[0]) != 5 or len(boards[1]) != 5 or len(state.cards) != 2:
            return None
        top = max(0.20, min(0.50, 0.50 - 0.20 * bet_frac))  # Bigger bets come from stronger hands.
        dead = list(state.variant.get("discarded") or [])
        return s007_share(list(state.cards), boards, dead, max(1, opponents), 1.0 - top, 1.0)
    except Exception:
        return None


'''
anchor = "\n\ndef safe_default(state):"
assert s.count(anchor) == 1
s = s.replace(anchor, "\n" + eng.rstrip() + "\n" + anchor)
old = "    elif street == 5:\n        if bet_frac >= 0.66:"
assert s.count(old) == 1
s = s.replace(old, '''    elif street == 5 and (s8 := s008_river(state, boards, opponents, bet_frac)) is not None:
        # S008: scoop-aware river call. Needs the price plus a margin (more multiway and when committing).
        ok = s8 >= odds + 0.03 + 0.02 * (opponents - 1) + (0.03 if committing else 0.0)
''' + old)
open(b + "s008/agent.py", "w").write(s); print("S008 built")
