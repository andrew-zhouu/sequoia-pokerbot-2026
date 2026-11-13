# Agent operating manual (read fully, every session)

Mission: win Sequoia **No Limit 2026** (variant "Pittsburgh") with a bot whose every decision runs in **< 1 ms**.
Humans: the user and their teammate. Every agent (Claude, Codex, other) follows this file.

## 0. Always-loaded context (keep it short)
1. This file. 2. `docs/RULES.md`: the competition rules, distilled. 3. `docs/DIRECTIVES.md`: standing orders from the humans.
Load only for the task at hand: `docs/STRATEGY.md` (**data-backed ideal strategy and field model; read before changing the bot**),
`docs/GAME_INSIGHTS.md` (early reasoning, superseded by STRATEGY where they differ), `docs/EVAL.md` (testing + data pipeline),
`strategies/README.md` (strategy index). If anything here conflicts with `starter-kit/RULES.md` or `starter-kit/AGENTS.md`,
the starter kit wins: fix our docs and log the fix.

## 1. Hard constraints (breaking one loses decisions or gets the bot rejected)
- `act()` returns in **< 1 ms** measured by the platform, memory (de)serialization included. Target p99 < 300 µs in our own timing.
  Overruns drain a 100 ms per-table bank, and a timeout means check/fold plus a lost decision. **No strategy ships without a latency measurement.**
- Stateless: nothing on `self` or in module globals may carry info between calls or tables (using globals that way **breaks the rules**).
  Per-table memory goes only in the returned `memory` bytes (keep < 16 KB, parse defensively, a truncated blob must not crash).
- **The upload test match has no time bank**, so a decision over 1 ms is a failure there, and failing more than 10% rejects the upload.
- Heavy work (tables, models, warm-up predictions) happens at **import time**. Production forks after import, so threads started at import die.
  Set the thread env vars to 1 at the top of `agent.py` before importing numpy/torch/numba (see RULES §Timing). Packaging limits are in RULES §Sandbox.
- Raise sizes: `int()` and clamp to `[min_amount, max_amount]`. Floats round down, and an out-of-range raise fails (facing a bet, it folds).
- Wrap memory parsing in try/except and reset on error: memory that crashes `act` comes back unchanged on every later turn.
- Imports: only stdlib, `requirements.txt` libraries, `poker_agent_sdk`, `poker_agent_protocol`. **Never** `poker_engine`/`pokerkit` in the bot.
  No network, subprocesses, file writes, or background threads.
- Always check legality with `state.can(...)`. `raise_to` is the **total** bet for the round. Handle `phase == "discard"` (legal action: `discard`).
- Use `state.config` (payouts, blinds, caps) and never hard-code it: payouts can be a random split of 100 per table.
- `starter-kit/` is organizers' reference code: **never modify it**. Our code lives in `bot/`, `tools/`, `strategies/`.

## 2. Repo map
`bot/` our submission (agent.py + shipped data) · `starter-kit/` organizers' kit (read-only) · `strategies/` one file per strategy + index
· `docs/` rules, directives, insights, eval · `log/CHANGELOG.md` every change · `log/COMMS.md` distilled human exchanges
· `bench/` latency + matched-seed comparison scripts · `tools/` scripts (`upload_bot.sh`).
`data/` (gitignored) holds round downloads and `hh.duckdb`.
Development and testing happen on the team build box (`~/work`), which mirrors tournament machines, or in a local venv (see `docs/EVAL.md` §Local venv).

## 3. Protocols (mandatory)
**P1 Changelog.** Every change to the repo appends one line to the top of `log/CHANGELOG.md`:
`YYYY-MM-DD | agent/human | area | what changed (≤15 words) | why/result`. The pre-commit hook rejects commits that don't stage it.
**P2 Comms.** After every message from a human, decide what is durably valuable (a fact, decision, rule, preference, result, idea).
Append it in ≤3 bullets to `log/COMMS.md`. If it is a standing instruction, also add or update it in `docs/DIRECTIVES.md`.
Skip pleasantries and log nothing that has no future value.
**P3 Strategies.** Any new strategy, variant, or parameter sweep gets `strategies/S###-slug.md` from `_TEMPLATE.md` and a row in
the index. Each evaluation run appends one result line (wins **and** shortcomings) to that file and updates the index row.
Never delete a failed strategy: mark it `dead` and record why. Negative results are data.
**P4 Latency gate.** Before calling a bot change done, record p50/p99/max `act` µs (see `docs/EVAL.md`) in the strategy file.
**P5 Definition of done (bot change):** `poker-agent check bot/agent.py` passes · a local `play` run with **0 failed decisions** ·
latency gate passes · strategy file + changelog updated.

## 4. Context hygiene
- Never read the whole SDK or hand-history files into context. Grep for what you need, and analyze histories with scripts that print summaries.
- Delegate broad reads to subagents and keep only conclusions. Keep docs terse: bullets, not prose. Edit instead of appending duplicates.
- Facts already in `docs/RULES.md` don't need re-deriving from the kit. If you find the rules doc wrong or incomplete, fix it.

## 5. One-time setup per clone
`git config core.hooksPath .githooks`: this enables the changelog-enforcing pre-commit hook.
