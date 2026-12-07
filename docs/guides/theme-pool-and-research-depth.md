# Theme Pool & Research Depth Guide

Use this guide to gather `5–30` grounded candidate themes before you pick what to write, and to control how deep Macy researches each step.

> **Reference:** [ADR-035](../adr/ADR-035-configurable-theme-pool-and-research-depth.md) · [User Guide](user-guide.md) · [Developer & CLI Guide](developer-guide.md) · [MCP Guide](../MCP.md)

---

## Quick Summary

- **Theme Pool (`5–30`):** Set how many candidate themes Macy brings to Gate 1 before you choose topics to draft.
- **Research Depth (`shallow`, `standard`, `deep`):** Control how much scraping, search, and AI extraction runs during discovery and briefing.
- **Two-Speed Funnel:** Screen `20–30` headlines cheaply in `shallow` mode, then run a `deep` brief only on your `1–3` winning topics.

---

## 1. How the Two-Speed Funnel Works

Macy splits topic research into two separate phases. Phase 1 finds many candidate themes. Phase 2 researches only the themes you approve at Gate 1.

```mermaid
flowchart TD
    A["Phase 1: Set Pool (5 to 30) and Depth"] --> B["Sample Sources Round-Robin"]
    B --> C{"Discovery Depth"}
    C -- "shallow" --> D["Save Headline and Snippet (No Full Scrape)"]
    C -- "standard or deep" --> E["Scrape Full Page + Extract Facts"]
    D --> F["Auto-Widen Window if Needed (7d -> 14d -> 30d)"]
    E --> F
    F --> G["Remove Covered and Rejected Stories"]
    G --> H["Score Remaining Candidates (Budget Guarded)"]
    H --> I["Gate 1: Review Shortlist (Found X / Target N)"]
    I --> J{"Approve Winner and Set Brief Depth"}
    J -- "shallow item" --> K["Lazy Hydrate Origin URL (Fallback to Snippet on 404)"]
    J -- "already hydrated" --> L["Run Phase 2 Evidence Sweep"]
    K --> L
    L --> M["Build Grounded Brief -> Write Draft -> Gate 2"]
```

---

## 2. Which Depth Mode Should You Pick?

Use this decision diagram to match your weekly budget and research goal.

```mermaid
flowchart LR
    Start["What Is Your Goal?"] --> Q1{"Want Maximum Choice (20 to 30 Themes)?"}
    Q1 -- "Yes" --> OptA["Recommended: shallow Discovery + deep Brief Override"]
    Q1 -- "No" --> Q2{"Need Real SEO Volume Pre-Score?"}
    Q2 -- "No" --> OptB["Default: standard Discovery (10 Themes) + standard Brief"]
    Q2 -- "Yes" --> OptC["Full Rigor: deep Discovery (5 to 15 Themes) + deep Brief"]
```

> [!TIP]
> The best cost-to-quality workflow is **`20–30` themes with `shallow` discovery**, then a per-theme **`deep` override** on the 1–3 topics you approve at Gate 1.

### Mode Comparison Table

| Mode | Pre-Gate-1 Page Scrape | Pre-Score SEO Volume | Brief Evidence Sources / Hits / Docs | Open-Web Queries | Est. Discovery Spend (`10` / `30` themes) | Est. Brief Spend | Best For |
|---|---|---|---|---|---|---|---|
| **`shallow`** | Skipped (`snippet_only`) | No | `1` source / `1` hit / `8` docs | `0` | `~$0.02–$0.04` / `~$0.05–$0.08` | `~$0.02` | Fast weekly triage across broad `20–30` pools |
| **`standard`** *(default)* | Full URL + Haiku extract | No | `3` sources / `2` hits / `15` docs | `0` | `~$0.06–$0.10` / `~$0.18–$0.28` | `~$0.04` | Balanced default weekly pipeline |
| **`deep`** | Full URL + richer pool | Yes (`keywords_for` / `lookup`) | `8` sources / `4` hits / `25` docs | `2` topic queries + fact extract | `~$0.12–$0.18` / `~$0.35–$0.55` | `~$0.10–$0.15` | High-stakes pillars & winners approved from `shallow` |

---

## 3. Step-by-Step Interactive Walkthroughs

Expand the workflow you want to run.

<details>
<summary><strong>Workflow A — Web Admin UI (Campaign Settings & Gate 1 Triage)</strong></summary>

### Set Defaults in Campaign Settings
1. Open **Workspace Settings** and click the **Campaign** tile.
2. Move the **Candidate Themes per Run** slider to a value from `5` to `30`.
3. Select **Default Research Depth** (`Shallow`, `Standard`, or `Deep`).
4. Keep **Auto-widen lookback window (7d to 14d to 30d)** checked so thin feeds find enough topics.
5. Check the live **Estimated Monthly Cost** label before you save.
6. Click **Save Campaign**.

> [!WARNING]
> If you select `20+` themes with `Deep` discovery, Macy shows a high-spend warning banner. Switch to `Shallow` discovery if you only plan to draft `1–3` posts per week.

### Triage Your Shortlist at Gate 1
1. Open **Weekly Report** and pick the latest run.
2. Check **Found / Target Themes** and **Research Depth** at the top of the report.
3. Use **Filter Themes** (`All`, `Recommended`, `Already Covered`, `Approved`, `Rejected`) or check **Hide already covered** to shrink the list.
4. Pick a per-theme **Brief Research Depth** (`shallow`, `standard`, or `deep`) next to a winning topic.
5. Click **Approve** to trigger lazy hydration and brief generation at your chosen depth.
6. Click **Bulk Reject Remaining** to clear all unchosen `scored` items in one click.

</details>

<details>
<summary><strong>Workflow B — Unified CLI (<code>macy run-week</code> and <code>macy brief</code>)</strong></summary>

Use CLI flags to override the theme pool or research depth for one run without changing saved campaign settings.

### Gather a Broad Pool Cheaply (`shallow`), Then Deep-Brief a Winner
```sh
# 1. Gather 25 candidate themes with shallow snippet screening
uv run macy run-week my-workspace --themes 25 --depth shallow

# 2. Approve a topic and generate a deep editorial brief with lazy hydration
uv run macy brief --workspace my-workspace --topic-id <OPPORTUNITY_UUID> --depth deep
```

### Offline Test Run (Zero API Spend)
```sh
uv run macy run-week my-workspace --themes 20 --depth shallow --offline
```

> [!NOTE]
> Passing `--themes` below `5` or above `30`, or an invalid `--depth`, exits immediately with CLI error code `2`.

</details>

<details>
<summary><strong>Workflow C — MCP Agent Loop (with Sequence Diagram)</strong></summary>

AI agents can gather `5–30` grounded candidate documents, list scored Gate 1 topics, approve a winner, and override brief depth over MCP.

```mermaid
sequenceDiagram
    participant Agent as MCP Client / Agent
    participant MCP as Macy MCP Server
    participant Core as Engine (Research / Score / Brief)

    Agent->>MCP: macy_research_topic(max_themes=25, research_depth="shallow")
    MCP->>Core: Bounded round-robin collect (snippet_only)
    Core-->>MCP: Document pool + target_themes_count=25
    MCP-->>Agent: Grounded documents + run_id

    Agent->>MCP: macy_score_topics(run_id)
    Core-->>MCP: Pre-filter covered -> score candidates (partial-cap safe)
    MCP-->>Agent: Ranked opportunities (up to 25)

    Agent->>MCP: macy_list_topics_awaiting_approval(limit=25)
    MCP-->>Agent: Scored Gate 1 candidates

    Agent->>MCP: macy_decide_topic(opportunity_id, "approved")
    Agent->>MCP: macy_get_editorial_brief(opportunity_id, research_depth="deep")
    MCP->>Core: Lazy hydrate primary URL -> 8-source deep evidence sweep
    Core-->>Agent: Grounded brief + hydration_fallback flag
```

### Example Tool Arguments
- `macy_research_topic(workspace_id="<UUID>", max_themes=25, research_depth="shallow")`
- `macy_list_topics_awaiting_approval(workspace_id="<UUID>", limit=25)` *(defaults to campaign target, capped at `30`)*
- `macy_get_editorial_brief(workspace_id="<UUID>", opportunity_id="<UUID>", research_depth="deep")`

</details>

---

## 4. What Happens in Edge Cases?

<details>
<summary><strong>Why did Macy return fewer themes than my target?</strong></summary>

Macy never invents ungrounded topics to pad your shortlist (`ADR-004`). Every theme must link to a real retrieved URL. When sources return fewer unique items than your target, Macy auto-widens the window (`7d -> 14d -> 30d` when enabled) and shows the real **Found / Target Themes** count plus an **Auto-widened** banner.

</details>

<details>
<summary><strong>What if a 30-theme run hits the run budget cap mid-scoring?</strong></summary>

Macy keeps every theme scored before the cap tripped, marks the run with `partial_shortlist=True`, and displays a **Partial shortlist** warning in Gate 1. You still keep and review those scored topics instead of losing the run.

</details>

<details>
<summary><strong>What if a <code>shallow</code> URL returns HTTP 404 or a paywall when I approve it?</strong></summary>

Lazy hydration checks the origin URL once when you approve the topic. If the site returns `404`, a paywall, or a timeout, Macy falls back to the verified RSS or search snippet saved during discovery and sets `hydration_fallback=True` so your brief still succeeds cleanly.

</details>

<details>
<summary><strong>Can one busy RSS feed fill all 30 slots by itself?</strong></summary>

No. Phase 1 samples active sources round-robin with a per-source fairness cap (`max_per_source`) first, and only uses remaining overflow after quieter sources contribute their items.

</details>
