# <Action-Oriented Guide Title>

<One or two short active-voice sentences stating what the reader accomplishes with this guide.>

> **Reference:** [ADR-NNN](../adr/ADR-001-orchestration.md) · [Feature FNN](../features/F01-access-and-workspaces.md) · [Plan MN](../plans/README.md) · [Related Guide](../guides/user-guide.md)

---

## Quick Summary

- **<Key Concept 1>:** <One short sentence explaining what it controls and its safe bounds.>
- **<Key Concept 2>:** <One short sentence explaining the default mode vs. opt-in mode.>
- **<Recommended Path>:** <One short sentence telling the reader which option fits 80% of cases.>

---

## 1. How It Works

<Two or three short sentences introducing the end-to-end flow before the diagram.>

```mermaid
flowchart TD
    A["Step 1: Input or Trigger"] --> B{"Mode or Capability Enabled?"}
    B -- "Default (Slim / Pocket)" --> C["Run Core Path (Zero Extra Overhead)"]
    B -- "Opt-In (Team / Cloud)" --> D["Run Extended Path"]
    C --> E["Verify Output & Record Event"]
    D --> E
```

---

## 2. Which Option Should You Pick?

<One sentence introducing the decision diagram and comparison table.>

```mermaid
flowchart LR
    Start["Your Use Case"] --> Q1{"Solo or Stateless?"}
    Q1 -- "CLI / Agent Only" --> T0["Tier 0: macy[core] --stateless"]
    Q1 -- "Solo Local UI" --> T1["Tier 1: compose.pocket.yaml"]
    Q1 -- "Shared Team" --> T2["Tier 2: compose.team.yaml / PaaS"]
```

| Mode / Option | Extra Containers / Deps | Default State | Best For |
|---|---|---|---|
| **`<option-a>`** *(default)* | None | Enabled | Solo operators and lightweight installs |
| **`<option-b>`** | `<optional extra>` | Opt-in | Multi-user teams or advanced workflows |

> [!TIP]
> <One practical recommendation helping non-technical or time-pressed users pick the simplest safe default.>

---

## 3. Step-by-Step Walkthroughs

Expand the surface you use.

<details>
<summary><strong>Workflow A — Visual Web UI</strong></summary>

1. Open **<Screen Name>** in the top bar.
2. Select **<Option>** and enter `<value>`.
3. Click **<Primary Button>** to save.

</details>

<details>
<summary><strong>Workflow B — CLI (<code>macy &lt;command&gt;</code>)</strong></summary>

```sh
uv run macy <command> --flag <value>
```

</details>

<details>
<summary><strong>Workflow C — MCP Agent Tooling</strong></summary>

Call `<macy_tool_name>` with `<parameter>` and inspect `<field>` in the JSON result.

</details>

---

## 4. Verification & Troubleshooting

Run this check to confirm your setup works:

```sh
uv run macy <command> --check
```

| Symptom / Error Code | Cause | Fix |
|---|---|---|
| `<ERROR_CODE>` | <Plain-language cause> | <Exact one-step fix> |

<!--
~80% ASD-STE100 Authoring Checklist (remove this comment block when instantiating):
1. Active voice only ("Macy validates the token", not "The token is validated").
2. Imperative verb first in numbered steps ("Click Approve", "Run macy init").
3. One instruction per numbered step; <= 20 words per step, <= 25 words per prose sentence.
4. One consistent term per concept; keep exact CLI flags, extras, and identifiers in backticks (~20% technical exception).
5. Include top `> **Reference:**` bar, at least one Mermaid diagram (quote labels with parentheses/brackets), and a troubleshooting table.
-->
