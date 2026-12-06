---
description: Mandatory ~80% ASD-STE100 writing, Mermaid diagram, template, and cross-reference rules for all files under docs/.
---

# Documentation Rules (`docs/`)

When creating or editing any Markdown file under `docs/`:

1. **Activate `documentation-and-adrs`** (`.agents/skills/documentation-and-adrs/SKILL.md`) and start from the matching template in `docs/templates/` (`adr.md`, `feature.md`, `pr-plan.md`, or `guide.md`).
2. **Write in ~80% ASD-STE100:**
   - Active voice in explanations; imperative verbs first in numbered steps.
   - One action per step (`<= 20` words); short sentences (`<= 25` words); consistent terminology.
   - Keep exact code symbols, CLI flags, package extras, and protocol names in backticks.
3. **Always include References + Diagrams:**
   - Add a `> **Reference:**` blockquote under the H1 linking related ADRs, features (`F01`–`F23`), plans (`M0`–`M17`), and guides.
   - Add at least one Mermaid diagram (`flowchart TD`, `flowchart LR`, or `sequenceDiagram`) for multi-step flows, decisions, or system topologies. Quote any node label containing `()`, `[]`, or `:`.
4. **Keep Indexes & Hygiene Green:**
   - Update `docs/README.md`, `docs/adr/README.md`, `docs/features/README.md`, or `docs/plans/README.md` whenever adding or changing statuses.
   - Use relative repo links only (never `file:///` or local machine paths) and verify `uv run python scripts/check_oss_hygiene.py` exits `0`.
