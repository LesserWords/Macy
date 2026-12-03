---
name: documentation-and-adrs
description: Records architectural decisions (ADRs), feature specs, plans, and user/developer guides following Macy's ~80% ASD-STE100 standard, Mermaid diagram rules, and docs/templates/ conventions. Use whenever making architectural decisions, changing APIs/CLI/MCP tools, shipping features, or writing/updating any Markdown file in docs/ or README.md.
---

# Documentation and ADRs (Macy Standard)

> **Reference:** [Documentation Index](../../../docs/README.md) · [ADR Template](../../../docs/templates/adr.md) · [Guide Template](../../../docs/templates/guide.md) · [Feature Template](../../../docs/templates/feature.md) · [PR Plan Template](../../../docs/templates/pr-plan.md)

## Overview

Document decisions and workflows clearly so both humans and AI agents can act without guessing. Code shows *what* runs; documentation explains *why* you chose it, *how* components connect visually, and *which exact steps* to run.

## Mandatory Macy Conventions

Before you create or edit any doc in this repository, match Macy's established structure:

1. **Use the exact template in `docs/templates/`:**
   - Architectural decisions → `docs/adr/ADR-NNN-<slug>.md` from `docs/templates/adr.md` (sequential numbering; update `docs/adr/README.md`).
   - User, operator, or visual guides → `docs/guides/<slug>.md` from `docs/templates/guide.md` (reference example: `docs/guides/theme-pool-and-research-depth.md`).
   - Feature specs → `docs/features/FNN-<slug>.md` from `docs/templates/feature.md` (paired with `openspec/specs/`).
   - Milestone plans → `docs/plans/M<N>.md` (Red → Green TDD slices + exit gates; update `docs/plans/README.md`).
2. **Apply ~80% ASD-STE100 (Simplified Technical English):**
   - Write in **active voice** (*"Caddy proxies `/mcp` to `macy-mcp`"*, not *"`/mcp` is proxied by Caddy"*).
   - Start procedural steps with an **imperative verb** (*"Run `macy mcp --check`"*, *"Click **Save**"*).
   - Put **one action per numbered step** (aim for `<= 20` words in steps, `<= 25` words in prose sentences).
   - Use **one consistent term per concept** across docs.
   - **20% pragmatic exception:** Keep exact CLI flags, Python extras (`macy[core]`), SQL column names, and standard software terms (`OAuth 2.1`, `webhook`, `migration`, `tenant`) in backticks instead of unnatural paraphrases.
3. **Include References & Mermaid Diagrams:**
   - Place a `> **Reference:**` blockquote directly under the title linking related ADRs, features, guides, and plans.
   - Include at least one **Mermaid diagram** (`flowchart TD`, `flowchart LR`, or `sequenceDiagram`) whenever a doc explains a pipeline, decision tree, auth flow, or deployment topology. Quote node labels that contain parentheses or special characters (`A["Step 1 (Optional)"]`).
4. **Preserve OSS Hygiene:**
   - Never include local machine paths, `file:///` URIs, personal usernames, or private brand names (`uv run python scripts/check_oss_hygiene.py` must exit `0`).

## ADR Lifecycle

```mermaid
flowchart LR
    P["Proposed"] --> A["Accepted"]
    A --> S["Superseded by ADR-XXX"]
```

- **Never rewrite history.** To change an accepted decision, write a new ADR and mark the old one `Superseded by ADR-XXX`.
- **Link both ways.** Every ADR links its features and plan items (`M<N>-<NN>`), and `docs/adr/README.md` lists every ADR.

## Inline Code Comments

- Comment the **why** and non-obvious invariants (citing `ADR-NNN` where relevant), never *what* obvious code already states.
- Delete dead or commented-out code (`vulture` enforces dead-code hygiene in CI).

## Verification Checklist

- [ ] Matches the corresponding template in `docs/templates/`.
- [ ] Follows ~80% ASD-STE100 (active voice, imperative steps, short sentences, tables over walls of text).
- [ ] Includes top `> **Reference:**` links and valid relative Markdown links.
- [ ] Includes Mermaid diagram(s) with quoted special-character node labels.
- [ ] `docs/README.md`, `docs/adr/README.md`, or `docs/plans/README.md` updated if a new file was added.
- [ ] `uv run python scripts/check_oss_hygiene.py` exits `0`.
