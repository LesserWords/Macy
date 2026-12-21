# ADR-047: Send to AI — One Prompt Assembly, Three Targets, Results as Proposals

**Status:** Accepted · **Date:** 2026-12-15 · **Deciders:** Product owner
**Related:** features `F13`, `F15`, `F19`, `F21`, `ADR-002`, `ADR-016`, `ADR-028`, `ADR-031`, `ADR-037`, `ADR-042`, `ADR-048`

> **Reference:** [M18-06 change](../../openspec/changes/archive/2026-12-15-m18-06-studio-parity-send-to-ai/proposal.md) · [design](../../openspec/changes/archive/2026-12-15-m18-06-studio-parity-send-to-ai/design.md) · [ADR-016](ADR-016-spend-control.md) · [ADR-031](ADR-031-zero-key-adapters-and-guided-onboarding.md)

## Context

- **Ask AI to Fix has four limits** (`POST /drafts/{id}/fix`). It runs `revise_draft`, which writes a new revision from the brief. It always uses the paid workspace `llm`. It drops manual edits. It stops at the 2-revision cap (`F13` AC3), and Studio applies its result with no diff.
- **Three ways to run AI.** The owner has US$ 11 a month on OpenRouter, a local Ollama, and a chat agent (Claude Code or Claude Desktop) connected over MCP. The owner wants to choose per action.
- **`rewrite.rewrite_draft` fits a proposal flow.** It returns a `ContentDraft` and stores nothing. Non-OpenRouter adapters already get `template + Input JSON`.

## Options considered

| Option | Complexity | Cost | Fit |
|---|---|---|---|
| **A. Server assembles once; targets `integrated`, `local`, `chat`; draft results are proposals that a human accepts as an inline edit** (chosen) | Medium | No spend for `local` (local hosts only) and `chat` | Same prompt everywhere; manual edits kept; cap untouched; gates stay human |
| B. Keep `revise_draft` revisions for every target | Low | Same | Uses the 2-revision cap; no diff; chat results bypass review |
| C. Embed a tool-calling chat agent in Studio | High | Many calls per request | Over budget; duplicates the chat apps the owner already has |
| D. Build prompts in the browser | Low | Same | Drifts from CLI and MCP; templates and brand rules spread to the client |

## Decision

Select **Option A**.

1. **Assembly.** One assembly helper behind two services: `build_ai_action(kind, subject, instructions, passage?)` for draft kinds (core) and `build_brief_ai_action` for brief kinds (`editorial-pipeline`, because `ADR-042` gates by service name). Kinds:
   - `apply_findings`, `change_request`, `improve`, `simplify`, `seo_optimize`, `adapt_brand`, `image_prompt` (accepted through `update_image_slot(prompt=…)`, not `PATCH`, `ADR-048`);
   - `regenerate_brief`, `revise_brief`.

   It returns the template ID, `prompt_version`, the JSON input, `prompt_text` and the output schema.
2. **Targets.**
   - `integrated` uses the workspace `llm` port.
   - `local` uses a new optional port `llm_local` (`ollama` or `openai_compat`). Per workspace, not inheritable. Both plugins take a configurable base URL and key, and `validate_llm_base_url` blocks only metadata names and link-local literals, so a new helper `require_local_llm_url` runs after it and resolves the host: it needs every resolved address loopback (`127.0.0.0/8`, `::1`) or RFC 1918 / ULA (`fc00::/7`), and none link-local, unspecified, multicast or metadata (`169.254.0.0/16`, `fd00:ec2::254`). (`ipaddress.is_private` alone is not enough: it is true for `169.254.169.254`, `0.0.0.0`, `fe80::1` and `fd00:ec2::254`.) It runs at save and again in `_resolve_llm_adapter(port="llm_local")`, which also covers `OLLAMA_BASE_URL` defaults. Without `llm_local` the action fails; it never falls back to `llm` or `OpenRouterLLM()`. **Public hosts are refused.** The adapter's transport connects only to the checked addresses and follows no redirects, and a private (non-loopback) host runs at US$ 0 only with `free_local` set by an admin (#151, `ADR-016`). A LAN proxy (LiteLLM, Ollama cloud models) that forwards to a paid service is therefore the admin's explicit choice. The shipped `llm` port still records non-OpenRouter adapters at US$ 0 (`engine/llm.py`); that gap is a separate task, outside `M18-06`.
   - `chat` makes no server LLM call. Studio copies `prompt_text`, and MCP renders it as the prompt `macy_ai_action`.
3. **Proposals.**
   - Draft kinds return a proposal, which Studio shows as a diff. **Accept** writes it through the inline edit (`PATCH /drafts/{id}`), so the status returns to `draft` and needs a check.
   - A proposal never creates a revision, approves, declines, publishes or decides a topic.
   - Chat results come back by paste, or by `macy_propose_draft_edit` (stored in `ai_proposals`, with `base_revision` and `base_body_sha256`).
   - Until S15 adds `ai_proposals`, **Accept** is an inline edit that sends `base_body_sha256` and is refused with a conflict if the saved body changed. `draft.edited` carries `ai_action {kind, target}` and the actor as unverified client metadata, with no `proposal_id` (known provenance gap). From S15, accepting a stored proposal checks the workspace, the draft and once-only, and `draft.edited` carries `proposal_id`.
   - `run_ai_action` refuses drafts outside `EDITABLE_DRAFT_STATUSES` before the LLM call.
   - `POST /drafts/{id}/fix` is removed.
4. **Briefs.** Brief kinds create a new brief version: Gate 1 has passed, and older versions stay. They support `integrated` and `local` only, until a structured paste-back exists.
5. **Spend** (`ADR-016`). A preview estimates the cost from `usage_ledger` history (stage and model, 90 days) with no network call. Before an `integrated` call, `check_monthly_budget` gets `estimated_cost = 1.5 × estimate` and refuses when month spend plus it reaches the monthly cap; nothing is held, and the run cap does not apply. An `unknown` estimate needs explicit confirmation.
6. **Roles** (`ADR-037`, `ADR-042`). Any member may preview and copy. `editor` and above may run `integrated` or `local`, accept or discard a proposal, or send `macy_propose_draft_edit`. `owner` and `admin` set `llm_local`. Every new service gets an `ACTION_ROLES` entry. Draft actions, proposals, image slots and the publications list are core: no manifest `services` entry, MCP tools in `core-compliance` `mcp_tools`. Brief actions, brief view, re-run stage and the campaign estimate are `editorial-pipeline` services.

```mermaid
flowchart LR
    A["Action + subject"] --> B["services.build_ai_action"]
    B -->|"integrated"| L["llm port"]
    B -->|"local"| O["llm_local port"]
    B -->|"chat"| C["Copy or MCP prompt"]
    L --> P["Proposal"]
    O --> P
    C -->|"paste or macy_propose_draft_edit"| P
    P -->|"Accept"| E["Inline edit, then check"]
```

## Consequences

- **Easier:**
  - corrections cost US$ 0 with `local` or `chat`;
  - the same prompt in Studio, MCP and logs;
  - manual edits survive;
  - unlimited human-accepted corrections, while the automatic pipeline keeps its cap.
- **Harder:**
  - a new port and a new table (`ai_proposals`, S15);
  - two new rewrite modes need eval coverage;
  - accepted AI text is logged as a human edit, so the `draft.edited` event must carry the proposal ID for provenance.

## Revisit when

- More than 30 % of accepted proposals are later declined at Gate 2. Reassess the default modes and prompts.
- The estimate differs from the actual cost by more than 2× on more than 20 % of calls over 30 days. Add provider price lookups.
- Owners ask for chat round trips on briefs. Add a structured brief proposal.

## Action items

- [x] `M18-06` S3 — assembly, preview, chat paste-back (#175, #199).
- [x] `M18-06` S4 — integrated target, projected cap check, remove `/fix` (#204).
- [x] `M18-06` S5 — `llm_local` port (#208).
- [x] `M18-06` S15 — `macy_ai_action`, `macy_propose_draft_edit`, `ai_proposals` (#203).
- [ ] `M18-06` S8c — `image_prompt` kind: service, spend, `ai_proposals.kind` and `slot_id`, MCP and REST (S1); Studio (S2) (#211).
