# Changelog (newest first; one line per change; mandatory, see AGENTS.md P1)
Format: `YYYY-MM-DD | agent/human | area | what changed (≤15 words) | why/result`

2026-11-12 | claude | docs | EVAL sim-harness pitfalls; S002 latency estimates (discard ~328 eval7 calls) | Feasibility review (4-agent workflow)
2026-11-12 | claude | docs | EVAL: data-budget section (what 10k real hands can and can't support) | User: 10k+ hands incoming
2026-11-12 | claude | docs | RULES/AGENTS/EVAL updated from official page; S001/S002 strategy stubs added | Scoring, no-bank upload test, legality, runtime facts
2026-11-12 | claude | repo | Resolved .gitignore merge conflict: kept data/jsonl and bench/ ignores | Merge f065577
2026-11-12 | claude | repo | Merged Andrew's baseline bot (f065577) with agent-paradigm docs | Sync before push
2026-11-12 | claude | process | Agent paradigm: AGENTS/CLAUDE.md, docs/, strategies/, log/, changelog pre-commit hook | User request: agents always know rules, log everything
2026-11-12 | human | repo | Added organizers starter kit + bot/ copy of starter agent (commit 0704b6b) | Project start
