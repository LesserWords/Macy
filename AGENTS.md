---
description: Workspace engineering, modularity, test-first TDD, and ~80% ASD-STE100 documentation rules for Macy.
---

# Macy — Agentic Engineering & Documentation Rules

> **Reference:** [Documentation Index](docs/README.md) · [ADR Index](docs/adr/README.md) · [Delivery Plan](docs/plans/README.md) · [Developer Guide](docs/guides/developer-guide.md)

## 1. Installed Workspace Skills & Commands

Activate these project skills whenever a task matches their domain:

| Skill / Command | Location | When to Activate |
|---|---|---|
| `architecture-designer` | `.agents/skills/architecture-designer/SKILL.md` | Designing architecture, evaluating trade-offs, authoring ADRs, or planning milestones |
| `documentation-and-adrs` | `.agents/skills/documentation-and-adrs/SKILL.md` | Writing or updating any file in `docs/`, `README.md`, ADRs, feature specs, or guides |
| `handoff` | `.agents/skills/handoff/SKILL.md` | Summarizing state into `$TMPDIR`/`%TEMP%` between PR slices |
| OpenSpec `/opsx:*` | `.claude/commands/opsx/*.md` | Proposing, validating, syncing, and archiving OpenSpec capability deltas |
| `macy-code-reviewer` (subagent) | `.claude/agents/macy-code-reviewer.md` | Reviewing a branch or PR against Macy invariants before opening a PR to `dev` (findings only) |

---

## 2. Architecture & Zero-Bloat Modularity Invariants

Macy serves solo CLI users, solo Pocket self-hosters, and multi-user marketing teams from one codebase **without bloating smaller tiers** (`ADR-005`, `ADR-029`, `ADR-030`, `ADR-036`–`ADR-039`).

```mermaid
flowchart LR
    T0["Tier 0: Stateless CLI & stdio MCP\nmacy[core] --stateless\n(0 Docker, 0 DB, 0 Web)"] --> T1["Tier 1: Solo Pocket\ncompose.pocket.yaml\n(1 App Container + DB, 0 .env)"]
    T1 --> T2["Tier 2: Turnkey Team\ncompose.team.yaml / PaaS\n(+ HTTPS, RBAC, OAuth MCP, Backups)"]
    T2 --> T3["Tier 3: Custom Prod\ncompose.yaml + compose.prod.yaml\n(Full Split Topology)"]
```

1. **Strict Services Boundary (`import-linter`):** `app.py`, `engine.cli`, `engine.mcp`, and `engine.api` import **only** `engine.services` and `engine.contracts` — never `engine.db` directly.
2. **Preserve Slim Package Extras (`pyproject.toml`):**
   - `macy[core]` must stay minimal for `--stateless` CLI and `stdio` MCP (never add `fastapi`, `uvicorn`, `psycopg`, `playwright`, or LLM SDKs to `core`).
   - Web UI dependencies (`fastapi`, `uvicorn`) belong in `[ui]`; browser auditing (`playwright`, `axe-playwright-python`) belongs in `[audit-browser]`.
   - Production containers serve prebuilt static frontend assets (`web/dist`) — never require a Node.js runtime in production containers or Python wheels.
3. **Gate Optional Features via Capability Plugins (`macy.capabilities`):**
   - Multi-user features (`team-collab` RBAC/invites, `remote-mcp` OAuth 2.1/tokens) must be modular capability plugins that stay **off or hidden by default in Solo Pocket (`POCKET_MODE=true`)** unless enabled by the workspace owner or Team stack (`compose.team.yaml`).
4. **Multi-Tenant & Spend Safety:** Every tenant table enforces `workspace_id` composite FKs (`tests/test_tenant_scoping.py`), and every paid API/LLM call checks `usage_ledger` caps before execution.

---

## 3. Mandatory Test-First Workflow (`Red → Green → Refactor`)

Follow [docs/plans/README.md](docs/plans/README.md) on every PR slice:

1. **OpenSpec First:** Propose or update the OpenSpec change and run `npx --yes @fission-ai/openspec@1.16.0 validate --all --strict --no-interactive`.
2. **Red (Failing Tests First):** Write failing unit, contract, and tenant-scoping tests for the slice before writing implementation code.
3. **Green & Refactor:** Write minimal code to pass, keeping cyclomatic/cognitive complexity within gates (`mccabe <= 10`, `complexipy <= 15`, `PR <= ~400` non-test lines).
4. **Universal Quality Gate:** Run `sh scripts/check.sh` (`ruff`, `mypy --strict`, `complexipy`, `vulture`, `lint-imports`, `jscpd`, `squawk`, `pytest >= 90%` branch coverage, `100% diff-cover`, `hotspots.py`, `check_oss_hygiene.py`, `openspec validate`). After a full run that failed only in named tests, fix them and run `sh scripts/check.sh --after-tests <test>...`; CI is then the full run ([runbook §6.2](docs/guides/milestone-delivery-runbook.md)).
5. **Code Review Before the PR:** Claude Code runs the review-only subagent `macy-code-reviewer` (`.claude/agents/macy-code-reviewer.md`) on the branch; other agents apply its invariant list by hand. Fix or answer every `block` and `high` finding, then paste the verdict and findings into the PR body under **Code review**.
6. **Multi-session milestones:** Follow [docs/guides/milestone-delivery-runbook.md](docs/guides/milestone-delivery-runbook.md): scope map, hotspot plan, the 15-item slice checklist before every PR, and one close-out PR that ticks `tasks.md`.

---

## 4. Documentation Standard (~80% ASD-STE100 + Diagrams + References)

All Markdown files in `docs/` and `README.md` must follow the `documentation-and-adrs` skill and the templates in [docs/templates/](docs/templates/):

- **Templates:** Use `adr.md` for ADRs, `feature.md` for features, `pr-plan.md` for PRs, and `guide.md` for guides/manuals.
- **~80% ASD-STE100 Style:**
  - Use **active voice** and **imperative verbs** in steps (*"Run `macy audit`"*, *"Click **Approve**"*).
  - Put **one instruction per numbered step** (`<= 20` words per step; `<= 25` words per prose sentence).
  - Prefer structured tables and `<details>` walkthroughs over long paragraphs.
  - Keep exact code identifiers, CLI flags, package extras, and standard protocol names in backticks (~20% technical exception).
- **Visuals & Traceability:**
  - Start every doc with a `> **Reference:**` bar linking its ADRs, features, plans, and sibling guides.
  - Include at least one **Mermaid diagram** (`flowchart` or `sequenceDiagram`) for workflows, architecture boundaries, or decision trees (quote labels containing parentheses or special characters).
  - Never commit local paths, `file:///` URIs, or private identifiers (`check_oss_hygiene.py`).

## 5. Agent Kit

Rules shared by every repo that uses the agent kit:

@.agents/rules/agent-kit.md

**Override of "Delegate only reads" (owner decision, 2026-12-21):** this repo is `egress: open`. A whole implementation task may run on the Antigravity harness when `agent-route route` returns `on agy`.
There, `agy` may write code and tests and may commit.
Claude runs the tests, checks, quality gate and independent heavy-model review. Read-only `agy -p` delegation stays read-only.
