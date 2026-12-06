---
name: handoff
description: Compact the current conversation into a handoff document for another agent to pick up between PR slices or milestones.
argument-hint: "What will the next session focus on?"
disable-model-invocation: true
---

Write a concise handoff document (~80% ASD-STE100) summarizing the current state so a fresh agent can continue the next PR slice cleanly. Save it to the OS temporary directory (`$TMPDIR`, `/tmp`, or `%TEMP%` on Windows) — never commit temporary handoff notes into the repository.

Include:
1. **Current branch, last commit SHA, and target PR slice** (for example, `M13-01` in `docs/plans/M13.md`).
2. **Suggested skills** to activate (`architecture-designer`, `documentation-and-adrs`).
3. **Reference links** by relative repo path (`docs/adr/...`, `docs/plans/...`, `openspec/...`) instead of duplicating committed specs.
4. **Verification state** (which tests/gates are red or green).

Redact all secrets, tokens, passwords, and personal identifiers.
