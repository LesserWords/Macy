# Claude Code Instructions

Follow all engineering, zero-bloat modularity, test-first TDD, and ~80% ASD-STE100 documentation rules in [AGENTS.md](AGENTS.md) and [docs/AGENTS.md](docs/AGENTS.md).

- Project skills live in `.claude/skills/` (`architecture-designer`, `documentation-and-adrs`, `handoff`).
- OpenSpec slash commands live in `.claude/commands/opsx/`.
- Before opening a PR, run the `macy-code-reviewer` subagent (`.claude/agents/`) on the branch and paste its verdict into the PR body (`AGENTS.md` §3 step 5).
